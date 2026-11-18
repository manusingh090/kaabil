import 'dart:async';
import 'dart:typed_data';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/state.dart';
import '../../app/theme.dart';
import '../../platform/sync/outbox.dart';
import '../../ui/widgets.dart';

class _TeacherData {
  _TeacherData(this.pending, this.students, this.missions);

  final List<Attempt> pending;
  final Map<String, StudentRow> students;
  final Map<String, Mission> missions;
}

/// Teacher mode: approve or send back mission evidence. Approval issues the student's credential and releases
/// the pay. Decisions go through the outbox, so they also work offline and send on reconnect.
class TeacherScreen extends StatelessWidget {
  const TeacherScreen({super.key});

  static Future<_TeacherData> _load(KaabilApi api) async {
    final pending = await api.pendingAttempts();
    final students = {for (final s in await api.teacherClass()) s.id: s};
    final missions = <String, Mission>{};
    for (final id in pending.map((a) => a.missionId).toSet()) {
      try {
        missions[id] = await api.mission(id);
      } on ApiException catch (_) {}
    }
    return _TeacherData(pending, students, missions);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: const Color(0xFFF4F5F8),
    body: Loader<_TeacherData>(
      load: () => _load(context.api),
      builder: (context, d, reload) => _TeacherBody(data: d, reload: reload),
    ),
  );
}

class _TeacherBody extends StatefulWidget {
  const _TeacherBody({required this.data, required this.reload});

  final _TeacherData data;
  final Future<void> Function() reload;

  @override
  State<_TeacherBody> createState() => _TeacherBodyState();
}

class _TeacherBodyState extends State<_TeacherBody> with AppStateRef {
  /// attempt id -> approve? Decided here; sent after a short undo window.
  final Map<String, bool> _decided = {};
  final Map<String, Timer> _timers = {};
  final Map<String, String> _notes = {};
  bool _syncing = false;

  static const _undoWindow = Duration(seconds: 5);

  Set<String> _queuedReviews(AppState app) => {
    for (final j in app.outbox.jobs.where((j) => j.kind == 'review')) j.data['attempt_id'] as String,
  };

  Future<void> _decide(Attempt a, bool approve) async {
    final app = context.appRead;
    if (!approve) {
      final note = await _askNote();
      if (note == null) return;
      _notes[a.id] = note;
    }
    setState(() => _decided[a.id] = approve);
    _timers[a.id]?.cancel();
    _timers[a.id] = Timer(_undoWindow, () => _commit(app, a.id));
  }

  Future<void> _commit(AppState app, String attemptId) async {
    _timers.remove(attemptId);
    final approve = _decided[attemptId];
    if (approve == null) return;
    await app.queue(
      OutboxJob(
        id: newUuid(),
        kind: 'review',
        createdAt: DateTime.now(),
        data: {'attempt_id': attemptId, 'approve': approve, 'note': _notes[attemptId] ?? '', 'title': 'Mission review'},
      ),
    );
    if (mounted) setState(() {});
  }

  void _undo(String attemptId) {
    _timers.remove(attemptId)?.cancel();
    setState(() => _decided.remove(attemptId));
  }

  Future<String?> _askNote() {
    final app = context.appRead;
    final ctrl = TextEditingController();
    final quick = [
      app.t('फ़ोटो साफ़ नहीं है', 'Photo is not clear'),
      app.t('सारे काम नहीं हुए', 'Not all steps done'),
      app.t('आवाज़ में और बताओ', 'Explain more in a voice note'),
    ];
    return showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(app.bi('वापस क्यों?', 'Why send back?')),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [for (final q in quick) ActionChip(label: Text(q), onPressed: () => ctrl.text = q)],
            ),
            const SizedBox(height: 10),
            TextField(
              controller: ctrl,
              decoration: InputDecoration(hintText: app.t('छात्र को संदेश', 'Note for the student')),
            ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: Text(app.t('रहने दें', 'Cancel'))),
          FilledButton(onPressed: () => Navigator.pop(context, ctrl.text.trim()), child: Text(app.bi('वापस भेजें', 'Send back'))),
        ],
      ),
    );
  }

  Future<void> _sync() async {
    final app = context.appRead;
    for (final id in _timers.keys.toList()) {
      _timers.remove(id)?.cancel();
      await _commit(app, id);
    }
    setState(() => _syncing = true);
    try {
      await app.sync();
      await widget.reload();
    } finally {
      if (mounted) setState(() => _syncing = false);
    }
  }

  @override
  void dispose() {
    // Leaving the screen ends the undo window: send what was decided.
    final app = appState;
    for (final id in _timers.keys.toList()) {
      _timers.remove(id)?.cancel();
      unawaited(_commit(app, id));
    }
    super.dispose();
  }

  void _openEvidence(Attempt a, String student, Mission? m) => showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (context) => _EvidenceSheet(attempt: a, student: student, mission: m),
  );

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final d = widget.data;
    final queued = _queuedReviews(app);
    final classes = {for (final s in d.students.values) 'कक्षा ${s.grade} ${s.section}'.trim()}.toList()..sort();
    final classLabel = classes.isEmpty ? app.t('मेरी कक्षा', 'My class') : classes.join(', ');
    final open = d.pending.where((a) => !_decided.containsKey(a.id) && !queued.contains(a.id)).length;
    final waiting = app.outbox.waiting.length;

    return Column(
      children: [
        Container(
          color: K.night,
          child: SafeArea(
            bottom: false,
            child: PhoneColumn(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 16, 20, 18),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                app.bi('शिक्षक मोड', 'Teacher mode').toUpperCase(),
                                style: const TextStyle(fontSize: 12, letterSpacing: .7, color: K.nightMuted),
                              ),
                              Text(
                                '${app.user?.name ?? ''} · $classLabel',
                                style: K.display(22, color: Colors.white, height: 1.15),
                              ),
                            ],
                          ),
                        ),
                        IconButton(
                          tooltip: app.t('मेरा खाता', 'My account'),
                          onPressed: () => context.push('/settings'),
                          icon: const Icon(Icons.person_rounded, color: Colors.white),
                        ),
                      ],
                    ),
                    const SizedBox(height: 14),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                      decoration: BoxDecoration(color: K.nightCard, borderRadius: BorderRadius.circular(16)),
                      child: Row(
                        children: [
                          Container(
                            width: 40,
                            height: 40,
                            decoration: BoxDecoration(color: app.online ? K.green : K.red, shape: BoxShape.circle),
                            child: Icon(
                              app.online ? Icons.cloud_done_rounded : Icons.cloud_off_rounded,
                              color: Colors.white,
                              size: 22,
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  app.online ? app.bi('ऑनलाइन', 'Online') : app.bi('ऑफ़लाइन', 'Offline'),
                                  style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15, color: Colors.white),
                                ),
                                Text(
                                  waiting > 0
                                      ? app.t('$waiting फ़ैसले भेजने बाकी', '$waiting decisions waiting to send')
                                      : app.t('सब भेजा गया', 'Everything is sent'),
                                  style: const TextStyle(fontSize: 12, color: K.nightMuted),
                                ),
                              ],
                            ),
                          ),
                          FilledButton(
                            onPressed: _syncing ? null : _sync,
                            style: FilledButton.styleFrom(
                              backgroundColor: Colors.white,
                              foregroundColor: K.ink,
                              minimumSize: const Size(0, 40),
                              padding: const EdgeInsets.symmetric(horizontal: 12),
                            ),
                            child: _syncing
                                ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                                : const Text('Cloud sync', style: TextStyle(fontSize: 13)),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
        Expanded(
          child: PhoneColumn(
            child: RefreshIndicator(
              onRefresh: _sync,
              child: ListView(
                padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
                children: [
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.baseline,
                    textBaseline: TextBaseline.alphabetic,
                    children: [
                      Expanded(
                        child: Text(
                          app.bi('जाँच बाकी', 'To approve'),
                          style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 17),
                        ),
                      ),
                      Text(
                        app.t('$open बाकी', '$open left'),
                        style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700, color: K.amber),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  if (d.pending.isEmpty)
                    EmptyState(
                      icon: Icons.task_alt_rounded,
                      title: app.bi('सब जाँच लिया', 'All caught up'),
                      body: app.t('छात्र मिशन भेजेंगे तो यहाँ दिखेंगे।', 'Student missions will show here when they send them.'),
                    ),
                  for (final a in d.pending) ...[
                    _ReviewCard(
                      attempt: a,
                      student: d.students[a.userId]?.name ?? app.t('छात्र', 'Student'),
                      mission: d.missions[a.missionId],
                      decision: _decided[a.id],
                      queued: queued.contains(a.id) || (_decided.containsKey(a.id) && !_timers.containsKey(a.id)),
                      onApprove: () => _decide(a, true),
                      onRedo: () => _decide(a, false),
                      onUndo: _timers.containsKey(a.id) ? () => _undo(a.id) : null,
                      onOpen: () => _openEvidence(a, d.students[a.userId]?.name ?? '', d.missions[a.missionId]),
                    ),
                    const SizedBox(height: 12),
                  ],
                  const SizedBox(height: 8),
                  Text(app.bi('मेरी कक्षा', 'My class'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 17)),
                  const SizedBox(height: 8),
                  if (d.students.isEmpty) Text(app.t('अभी कोई छात्र नहीं जुड़ा', 'No students yet'), style: K.small),
                  for (final s in (d.students.values.toList()..sort((a, b) => a.name.compareTo(b.name))))
                    Container(
                      padding: const EdgeInsets.symmetric(vertical: 10),
                      decoration: const BoxDecoration(
                        border: Border(bottom: BorderSide(color: K.nightLine)),
                      ),
                      child: Row(
                        children: [
                          CircleAvatar(
                            radius: 18,
                            backgroundColor: K.blueTint,
                            child: Text(
                              s.name.isEmpty ? '?' : String.fromCharCodes(s.name.runes.take(1)),
                              style: const TextStyle(color: K.blue),
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(s.name, style: const TextStyle(fontWeight: FontWeight.w600)),
                                Text(
                                  [
                                    s.hasProfile
                                        ? app.t('${s.skillsCount} ताकत', '${s.skillsCount} strengths')
                                        : app.t('कहानी बाकी', 'No story yet'),
                                    app.t('${s.approvedMissions} मिशन', '${s.approvedMissions} missions'),
                                  ].join(' · '),
                                  style: K.tiny,
                                ),
                              ],
                            ),
                          ),
                          if (s.pendingAttempts > 0)
                            Pill('${s.pendingAttempts}', bg: K.amberTint, fg: K.amber, icon: Icons.hourglass_top_rounded),
                        ],
                      ),
                    ),
                  const SizedBox(height: 16),
                  Text(
                    app.t(
                      'मंज़ूरी से छात्र को प्रमाणपत्र और पैसा मिलता है। ऑफ़लाइन भी काम करता है; इंटरनेट आते ही भेजता है।',
                      "Approval issues the student's credential and releases payment. Works offline; sends when connected.",
                    ),
                    style: K.tiny,
                  ),
                ],
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class _ReviewCard extends StatelessWidget {
  const _ReviewCard({
    required this.attempt,
    required this.student,
    required this.mission,
    required this.decision,
    required this.queued,
    required this.onApprove,
    required this.onRedo,
    required this.onUndo,
    required this.onOpen,
  });

  final Attempt attempt;
  final String student;
  final Mission? mission;
  final bool? decision;
  final bool queued;
  final VoidCallback onApprove;
  final VoidCallback onRedo;
  final VoidCallback? onUndo;
  final VoidCallback onOpen;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final meta = [
      app.t('${attempt.photoCount} फ़ोटो', '${attempt.photoCount} photos'),
      if (attempt.hasAudio) app.t('आवाज़', 'voice note'),
      if (attempt.checkStatus == 'needs_review') app.t('जाँच ज़रूरी', 'check carefully'),
    ].join(' · ');
    return KCard(
      border: K.nightLine,
      padding: const EdgeInsets.all(12),
      onTap: onOpen,
      child: Column(
        children: [
          Row(
            children: [
              _Thumb(photoKey: attempt.photoKeys.firstOrNull),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(student, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
                    Text(
                      mission?.title ?? app.t('मिशन', 'Mission'),
                      style: K.small,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                    Text(meta, style: K.tiny),
                  ],
                ),
              ),
              if (mission != null)
                Text(
                  formatInr(mission!.payInr),
                  style: const TextStyle(fontWeight: FontWeight.w700, color: K.green),
                ),
            ],
          ),
          const SizedBox(height: 10),
          if (decision == null && !queued)
            Row(
              children: [
                Expanded(
                  child: OutlinedButton(
                    onPressed: onRedo,
                    style: OutlinedButton.styleFrom(
                      minimumSize: const Size.fromHeight(44),
                      side: const BorderSide(color: Color(0xFFD0D4DD)),
                    ),
                    child: Text(app.bi('वापस भेजें', 'Redo')),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: FilledButton(
                    onPressed: onApprove,
                    style: FilledButton.styleFrom(backgroundColor: K.green, minimumSize: const Size.fromHeight(44)),
                    child: Text(app.bi('सही है', 'Approve'), style: const TextStyle(fontSize: 14)),
                  ),
                ),
              ],
            )
          else
            Container(
              height: 44,
              padding: const EdgeInsets.symmetric(horizontal: 12),
              decoration: BoxDecoration(
                color: decision == false ? K.amberTint : K.greenTint,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Row(
                children: [
                  Icon(
                    decision == false ? Icons.replay_rounded : Icons.check_circle_rounded,
                    size: 18,
                    color: decision == false ? K.amberInk : K.greenInk,
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      decision == false ? app.bi('वापस भेजा', 'Sent back') : app.bi('मंज़ूर', 'Approved, ₹ released'),
                      style: TextStyle(
                        fontSize: 14,
                        fontWeight: FontWeight.w700,
                        color: decision == false ? K.amberInk : K.greenInk,
                      ),
                    ),
                  ),
                  if (onUndo != null)
                    OutlinedButton(
                      onPressed: onUndo,
                      style: OutlinedButton.styleFrom(
                        minimumSize: const Size(0, 32),
                        padding: const EdgeInsets.symmetric(horizontal: 10),
                      ),
                      child: const Text('Undo', style: TextStyle(fontSize: 12)),
                    )
                  else
                    Text(app.t('भेजा', 'Sent'), style: K.tiny),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

/// Loads one evidence photo with the teacher's token (photos are never public).
class _Thumb extends StatefulWidget {
  const _Thumb({required this.photoKey, this.size = 56});

  final String? photoKey;
  final double size;

  @override
  State<_Thumb> createState() => _ThumbState();
}

class _ThumbState extends State<_Thumb> {
  late final Future<List<int>>? _bytes = widget.photoKey == null ? null : context.api.download(widget.photoKey!);

  @override
  Widget build(BuildContext context) {
    final size = widget.size;
    final placeholder = Container(
      width: size,
      height: size,
      decoration: BoxDecoration(color: K.nightLine, borderRadius: BorderRadius.circular(12)),
      child: const Icon(Icons.image_rounded, color: K.muted),
    );
    if (_bytes == null) return placeholder;
    return FutureBuilder<List<int>>(
      future: _bytes,
      builder: (context, snap) => snap.hasData
          ? ClipRRect(
              borderRadius: BorderRadius.circular(12),
              child: Image.memory(
                Uint8List.fromList(snap.data!),
                width: size,
                height: size,
                fit: BoxFit.cover,
                errorBuilder: (_, __, ___) => placeholder,
              ),
            )
          : placeholder,
    );
  }
}

class _EvidenceSheet extends StatelessWidget {
  const _EvidenceSheet({required this.attempt, required this.student, required this.mission});

  final Attempt attempt;
  final String student;
  final Mission? mission;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final checks = (attempt.aiCheck['checks'] as Map?)?.cast<String, dynamic>() ?? const {};
    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: .75,
      builder: (context, scroll) => ListView(
        controller: scroll,
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
        children: [
          Text(student, style: K.display(22)),
          Text(mission?.title ?? '', style: K.small),
          const SizedBox(height: 12),
          if (mission != null && mission!.steps.isNotEmpty) ...[
            Text(app.bi('काम', 'Steps'), style: const TextStyle(fontWeight: FontWeight.w700)),
            for (final s in mission!.steps) Text('• $s'),
            const SizedBox(height: 12),
          ],
          Wrap(spacing: 8, runSpacing: 8, children: [for (final k in attempt.photoKeys) _Thumb(photoKey: k, size: 150)]),
          const SizedBox(height: 12),
          if (attempt.transcript.isNotEmpty) ...[
            Text(app.bi('छात्र ने लिखा / कहा', 'Student wrote or said'), style: const TextStyle(fontWeight: FontWeight.w700)),
            Text('"${attempt.transcript}"', style: const TextStyle(fontStyle: FontStyle.italic)),
            const SizedBox(height: 12),
          ],
          if (attempt.hasAudio) Text(app.t('आवाज़ का नोट साथ है', 'A voice note is attached'), style: K.small),
          if (checks.isNotEmpty) ...[
            const SizedBox(height: 12),
            Text(app.bi('अपने-आप जाँच', 'Automatic checks'), style: const TextStyle(fontWeight: FontWeight.w700)),
            for (final e in checks.entries)
              Row(
                children: [
                  Icon(
                    e.value == true ? Icons.check_circle_rounded : Icons.cancel_rounded,
                    size: 16,
                    color: e.value == true ? K.green : K.grey,
                  ),
                  const SizedBox(width: 6),
                  Text(humanize(e.key)),
                ],
              ),
            Text(app.t('यह सिर्फ़ मदद है; फ़ैसला आपका।', 'Only a helper; the decision is yours.'), style: K.tiny),
          ],
        ],
      ),
    );
  }
}
