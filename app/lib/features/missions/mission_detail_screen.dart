import 'package:flutter/foundation.dart';
// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:image_picker/image_picker.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/state.dart';
import '../../app/theme.dart';
import '../../platform/sync/outbox.dart';
import '../../platform/voice/voice.dart';
import '../../ui/widgets.dart';
import 'mission_status.dart';

class _Detail {
  _Detail(this.mission, this.attempts);

  final Mission mission;
  final List<Attempt> attempts;
}

/// One mission: the steps, then evidence (photos, a voice note, a few words) sent to the teacher.
/// Evidence goes through the outbox, so it is kept on the phone until the server has it.
class MissionDetailScreen extends StatelessWidget {
  const MissionDetailScreen({super.key, required this.missionId});

  final String missionId;

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: PhoneColumn(
        child: Loader<_Detail>(
          load: () async {
            final api = context.api;
            return _Detail(await api.mission(missionId), await api.myAttempts());
          },
          builder: (context, d, reload) => _DetailBody(detail: d),
        ),
      ),
    ),
  );
}

class _DetailBody extends StatefulWidget {
  const _DetailBody({required this.detail});

  final _Detail detail;

  @override
  State<_DetailBody> createState() => _DetailBodyState();
}

class _DetailBodyState extends State<_DetailBody> with AppStateRef {
  final List<(Uint8List, String)> _photos = [];
  RecordedAudio? _voice;
  bool _recording = false;
  bool _redo = false;
  bool _sending = false;
  final _notes = TextEditingController();
  final Set<int> _ticked = {};

  Mission get _m => widget.detail.mission;

  Future<void> _addPhoto(ImageSource source) async {
    try {
      final file = await ImagePicker().pickImage(source: source, maxWidth: 1280, imageQuality: 70);
      if (file == null) return;
      final bytes = await file.readAsBytes();
      final name = file.name.toLowerCase();
      final ext = name.endsWith('.png') ? 'png' : (name.endsWith('.webp') ? 'webp' : 'jpg');
      setState(() => _photos.add((bytes, ext)));
    } catch (_) {
      if (mounted) toast(context, context.appRead.t('फ़ोटो नहीं ले पाए', 'Could not get the photo'));
    }
  }

  Future<void> _toggleVoice() async {
    final app = context.appRead;
    if (_recording) {
      final audio = await app.recorder.stop();
      setState(() {
        _recording = false;
        _voice = audio;
      });
      return;
    }
    if (await app.recorder.start()) setState(() => _recording = true);
  }

  Future<void> _submit() async {
    final app = context.appRead;
    if (_photos.isEmpty && _voice == null && _notes.text.trim().isEmpty) {
      toast(context, app.t('कम से कम एक फ़ोटो या आवाज़ भेजो', 'Add at least one photo or a voice note'));
      return;
    }
    setState(() => _sending = true);
    final job = OutboxJob(
      id: newUuid(),
      kind: 'attempt',
      createdAt: DateTime.now(),
      data: {
        'mission_id': _m.id,
        'title': _m.title,
        'transcript': _notes.text.trim(),
        'photos': [
          for (final (bytes, ext) in _photos)
            PendingFile(
              bytes: bytes,
              ext: ext,
              contentType: ext == 'png' ? 'image/png' : (ext == 'webp' ? 'image/webp' : 'image/jpeg'),
            ).toJson(),
        ],
        if (_voice != null)
          'audio': PendingFile(bytes: _voice!.bytes, ext: _voice!.ext, contentType: _voice!.contentType).toJson(),
      },
    );
    await app.queue(job);
    await app.setAccepted(_m.id, true);
    final sent = await app.sync();
    if (!mounted) return;
    toast(
      context,
      sent > 0 || app.outbox.attemptFor(_m.id) == null
          ? app.t('शिक्षक को भेज दिया!', 'Sent to your teacher!')
          : app.t('फ़ोन पर सेव है, इंटरनेट आते ही जाएगा', 'Saved on phone; it will send when online'),
    );
    context.pop();
  }

  @override
  void dispose() {
    if (_recording) appState.recorder.cancel();
    _notes.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final stage = stageOf(app, _m, widget.detail.attempts);
    final attempt = latestAttempt(_m, widget.detail.attempts);
    final canSend = stage == MissionStage.open || stage == MissionStage.accepted || (stage == MissionStage.redo && _redo);

    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
      children: [
        Row(
          children: [
            const BackCircle(fallback: '/missions'),
            const SizedBox(width: 10),
            Expanded(
              child: ScreenTitle(title: app.t('मिशन', 'Mission'), subtitle: _m.district, size: 22),
            ),
            ListenButton(text: () => '${_m.title}. ${_m.description} ${_m.steps.join('. ')}'),
          ],
        ),
        const SizedBox(height: 14),
        KCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: Text(_m.title, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 18)),
                  ),
                  Text(
                    formatInr(_m.payInr),
                    style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 20, color: K.green),
                  ),
                ],
              ),
              if (_m.description.isNotEmpty) ...[
                const SizedBox(height: 6),
                Text(_m.description, style: const TextStyle(fontSize: 14)),
              ],
              if (stage != MissionStage.open) ...[const SizedBox(height: 12), StageBar(stage: stage)],
            ],
          ),
        ),
        if (_m.steps.isNotEmpty) ...[
          const SizedBox(height: 16),
          Text(app.bi('क्या करना है', 'What to do'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
          const SizedBox(height: 6),
          for (var i = 0; i < _m.steps.length; i++)
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              controlAffinity: ListTileControlAffinity.leading,
              value: _ticked.contains(i),
              onChanged: (v) => setState(() => v == true ? _ticked.add(i) : _ticked.remove(i)),
              title: Text(_m.steps[i]),
            ),
        ],
        const SizedBox(height: 12),
        if (stage == MissionStage.checking || stage == MissionStage.saved)
          _InfoBox(
            icon: stage == MissionStage.saved ? Icons.cloud_upload_rounded : Icons.hourglass_top_rounded,
            color: K.amberTint,
            text: stage == MissionStage.saved
                ? app.t(
                    'तुम्हारे सबूत फ़ोन पर सेव हैं। इंटरनेट आते ही शिक्षक को जाएँगे।',
                    'Your evidence is saved on the phone and goes to the teacher when online.',
                  )
                : app.t(
                    'शिक्षक जाँच रहे हैं। मंज़ूरी पर पैसा और प्रमाणपत्र मिलेगा।',
                    'Your teacher is checking. Approval brings the money and a credential.',
                  ),
          ),
        if (stage == MissionStage.paid)
          _InfoBox(
            icon: Icons.verified_rounded,
            color: K.greenTint,
            text: app.t(
              'मंज़ूर! ${formatInr(_m.payInr)} बटुए में। प्रमाणपत्र Wallet में है।',
              'Approved! ${formatInr(_m.payInr)} is in your wallet, and the credential too.',
            ),
            action: TextButton(onPressed: () => context.push('/wallet'), child: Text(app.t('बटुआ', 'Wallet'))),
          ),
        if (stage == MissionStage.redo && !_redo)
          _InfoBox(
            icon: Icons.replay_rounded,
            color: K.amberTint,
            text: attempt?.reviewNote.isNotEmpty == true
                ? app.t('शिक्षक: "${attempt!.reviewNote}"', 'Teacher: "${attempt.reviewNote}"')
                : app.t('शिक्षक ने फिर से करने को कहा है।', 'Your teacher asked you to redo it.'),
            action: TextButton(onPressed: () => setState(() => _redo = true), child: Text(app.t('फिर करो', 'Redo'))),
          ),
        if (canSend) ...[
          Text(app.bi('सबूत भेजो', 'Send proof'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (var i = 0; i < _photos.length; i++)
                Stack(
                  children: [
                    ClipRRect(
                      borderRadius: BorderRadius.circular(12),
                      child: Image.memory(_photos[i].$1, width: 84, height: 84, fit: BoxFit.cover),
                    ),
                    Positioned(
                      right: 2,
                      top: 2,
                      child: InkWell(
                        onTap: () => setState(() => _photos.removeAt(i)),
                        child: const CircleAvatar(
                          radius: 12,
                          backgroundColor: Colors.black54,
                          child: Icon(Icons.close, size: 14, color: Colors.white),
                        ),
                      ),
                    ),
                  ],
                ),
              if (_photos.length < 10) ...[
                _AddTile(
                  icon: Icons.photo_camera_rounded,
                  label: app.t('फ़ोटो लो', 'Camera'),
                  onTap: () => _addPhoto(kIsWeb ? ImageSource.gallery : ImageSource.camera),
                ),
                if (!kIsWeb)
                  _AddTile(
                    icon: Icons.photo_library_rounded,
                    label: app.t('गैलरी', 'Gallery'),
                    onTap: () => _addPhoto(ImageSource.gallery),
                  ),
              ],
            ],
          ),
          const SizedBox(height: 12),
          KCard(
            child: Row(
              children: [
                MicButton(recording: _recording, onTap: _toggleVoice, size: 52, ring: K.peach),
                const SizedBox(width: 12),
                Expanded(
                  child: _recording
                      ? Waveform(level: app.recorder.level, bars: 18)
                      : Text(
                          _voice == null
                              ? app.bi('आवाज़ में बताओ क्या किया', 'Say what you did')
                              : app.t(
                                  'आवाज़ रिकॉर्ड हुई · ${_voice!.duration.inSeconds} सेकंड',
                                  'Voice note · ${_voice!.duration.inSeconds} s',
                                ),
                          style: const TextStyle(fontSize: 14),
                        ),
                ),
                if (_voice != null && !_recording)
                  IconButton(
                    onPressed: () => setState(() => _voice = null),
                    icon: const Icon(Icons.delete_outline_rounded, color: K.muted),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _notes,
            minLines: 2,
            maxLines: 4,
            decoration: InputDecoration(hintText: app.t('या लिखो: क्या देखा, क्या किया', 'Or write: what you saw and did')),
          ),
          const SizedBox(height: 16),
          BigButton(
            label: app.bi('शिक्षक को भेजें', 'Send to teacher'),
            icon: Icons.send_rounded,
            busy: _sending,
            onPressed: _recording ? null : _submit,
          ),
          const SizedBox(height: 8),
          if (stage == MissionStage.accepted)
            TextButton(
              onPressed: () async {
                await app.setAccepted(_m.id, false);
                if (context.mounted) context.pop();
              },
              child: Text(app.bi('यह मिशन छोड़ दो', 'Leave this mission')),
            ),
          Text(
            app.t(
              'फ़ोटो में चेहरे न हों। सबूत सिर्फ़ तुम्हारे शिक्षक देखते हैं।',
              'Keep faces out of photos. Only your teacher sees the proof.',
            ),
            style: K.tiny,
            textAlign: TextAlign.center,
          ),
        ],
      ],
    );
  }
}

class _InfoBox extends StatelessWidget {
  const _InfoBox({required this.icon, required this.color, required this.text, this.action});

  final IconData icon;
  final Color color;
  final String text;
  final Widget? action;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 12),
    child: KCard(
      color: color,
      border: null,
      child: Row(
        children: [
          Icon(icon, color: K.ink),
          const SizedBox(width: 10),
          Expanded(child: Text(text, style: const TextStyle(fontSize: 14))),
          if (action != null) action!,
        ],
      ),
    ),
  );
}

class _AddTile extends StatelessWidget {
  const _AddTile({required this.icon, required this.label, required this.onTap});

  final IconData icon;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => SizedBox(
    width: 84,
    height: 84,
    child: KCard(
      padding: EdgeInsets.zero,
      radius: 12,
      dashed: true,
      border: K.lineStrong,
      onTap: onTap,
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(icon, color: K.blue),
          const SizedBox(height: 4),
          Text(label, style: const TextStyle(fontSize: 12, color: K.blue)),
        ],
      ),
    ),
  );
}
