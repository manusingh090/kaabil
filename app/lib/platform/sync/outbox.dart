import 'dart:convert';
import 'dart:math';

import 'package:kaabil_core/kaabil_core.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Random v4 UUID for client-made ids (attempts, sync events). Retries reuse the same id, so the server never
/// applies the same thing twice.
String newUuid() {
  final r = Random.secure();
  final b = List<int>.generate(16, (_) => r.nextInt(256));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  final h = b.map((x) => x.toRadixString(16).padLeft(2, '0')).join();
  return '${h.substring(0, 8)}-${h.substring(8, 12)}-${h.substring(12, 16)}-${h.substring(16, 20)}-${h.substring(20)}';
}

/// A file waiting to be uploaded with its job.
class PendingFile {
  PendingFile({required this.bytes, required this.ext, required this.contentType, this.key});

  factory PendingFile.fromJson(Json j) => PendingFile(
    bytes: base64Decode(j['b64'] as String),
    ext: j['ext'] as String,
    contentType: j['ct'] as String,
    key: j['key'] as String?,
  );

  final List<int> bytes;
  final String ext;
  final String contentType;

  /// Storage key once uploaded, so a retry after a half-finished send skips the files already up.
  String? key;

  Json toJson() => {'b64': base64Encode(bytes), 'ext': ext, 'ct': contentType, 'key': key};
}

/// One thing the student or teacher did while offline (or that has not reached the server yet).
class OutboxJob {
  OutboxJob({required this.id, required this.kind, required this.data, required this.createdAt, this.error});

  factory OutboxJob.fromJson(Json j) => OutboxJob(
    id: j['id'] as String,
    kind: j['kind'] as String,
    data: (j['data'] as Map).cast<String, dynamic>(),
    createdAt: DateTime.parse(j['created_at'] as String),
    error: j['error'] as String?,
  );

  /// Client UUID: the attempt id, the sync event id, or the review's own id.
  final String id;

  /// "attempt" (mission evidence), "event" (a sync event such as profile.facts_updated) or "review" (teacher).
  final String kind;
  final Json data;
  final DateTime createdAt;

  /// Set when the server refused the job; it then stays in the list for the person to see and remove.
  String? error;

  String get title => data['title'] as String? ?? kind;

  Json toJson() => {'id': id, 'kind': kind, 'data': data, 'created_at': createdAt.toIso8601String(), 'error': error};
}

/// Persistent queue, flushed in order whenever the server is reachable. Stored in shared_preferences (photos are
/// resized before they get here, so a handful of jobs stays small).
class Outbox {
  Outbox(this._prefs) {
    final raw = _prefs.getString(_key);
    if (raw != null) {
      try {
        jobs.addAll((jsonDecode(raw) as List).map((j) => OutboxJob.fromJson(j as Json)));
      } catch (_) {
        // A corrupt queue is dropped rather than crashing the app on start.
      }
    }
  }

  static const _key = 'kaabil.outbox';
  final SharedPreferences _prefs;
  final List<OutboxJob> jobs = [];
  bool _flushing = false;

  Iterable<OutboxJob> get waiting => jobs.where((j) => j.error == null);
  Iterable<OutboxJob> get failed => jobs.where((j) => j.error != null);

  Future<void> _save() => _prefs.setString(_key, jsonEncode(jobs.map((j) => j.toJson()).toList()));

  Future<void> add(OutboxJob job) async {
    jobs.add(job);
    await _save();
  }

  Future<void> remove(String id) async {
    jobs.removeWhere((j) => j.id == id);
    await _save();
  }

  Future<void> clear() async {
    jobs.clear();
    await _prefs.remove(_key);
  }

  OutboxJob? attemptFor(String missionId) =>
      waiting.where((j) => j.kind == 'attempt' && j.data['mission_id'] == missionId).firstOrNull;

  /// Sends every waiting job. Stops at the first network failure (the rest wait for the next try).
  /// Returns how many jobs were delivered.
  Future<int> flush(KaabilApi api) async {
    if (_flushing) return 0;
    _flushing = true;
    var sent = 0;
    try {
      for (final job in waiting.toList()) {
        try {
          await _send(api, job);
          jobs.remove(job);
          sent++;
        } on ApiException catch (e) {
          if (e.isNetwork || e.status >= 500 || e.status == 401) break;
          job.error = e.message;
        }
        await _save();
      }
    } finally {
      _flushing = false;
      await _save();
    }
    return sent;
  }

  Future<void> _send(KaabilApi api, OutboxJob job) async {
    switch (job.kind) {
      case 'attempt':
        final photos = (job.data['photos'] as List? ?? const []).map((p) => PendingFile.fromJson(p as Json)).toList();
        for (final p in photos) {
          p.key ??= await api.upload(p.bytes, kind: 'photo', ext: p.ext, contentType: p.contentType);
          job.data['photos'] = photos.map((x) => x.toJson()).toList();
          await _save();
        }
        String? audioKey;
        final audio = job.data['audio'] == null ? null : PendingFile.fromJson(job.data['audio'] as Json);
        if (audio != null) {
          audio.key ??= await api.upload(audio.bytes, kind: 'audio', ext: audio.ext, contentType: audio.contentType);
          job.data['audio'] = audio.toJson();
          audioKey = audio.key;
        }
        await api.submitAttempt(
          job.data['mission_id'] as String,
          id: job.id,
          photoKeys: [for (final p in photos) p.key!],
          audioKey: audioKey,
          transcript: job.data['transcript'] as String? ?? '',
        );
      case 'event':
        final result = await api.syncEvents([
          {
            'id': job.id,
            'type': job.data['type'],
            'payload': job.data['payload'],
            'created_at': job.createdAt.toUtc().toIso8601String(),
          },
        ]);
        final error = result.rejected[job.id];
        if (error != null) throw ApiException(400, 'rejected', error);
      case 'review':
        try {
          await api.reviewAttempt(
            job.data['attempt_id'] as String,
            approve: job.data['approve'] as bool,
            note: job.data['note'] as String? ?? '',
          );
        } on ApiException catch (e) {
          if (e.code != 'already_reviewed') rethrow; // a retry after the first send landed
        }
      default:
        throw ApiException(400, 'unknown_job', 'Unknown outbox job ${job.kind}');
    }
  }
}
