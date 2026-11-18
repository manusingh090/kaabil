import 'dart:async';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/theme.dart';
import '../../platform/voice/voice.dart';
import '../app.dart';
import '../reply_player.dart';
import '../state.dart';
import 'card_screen.dart';

/// Records an answer and returns the audio. Swappable in tests.
typedef Recorder = ({Future<bool> Function() start, Future<RecordedAudio?> Function() stop});

/// "Know me": Kaabil asks up to five questions about daily life, reads the profile back, and saves it.
///
/// The screen follows the `stage` in each reply: interview (question + mic or typing), readback
/// (summary with Yes / Change), saved (the Kaabil Card), alert (calm message, no more questions).
class KnowMeScreen extends StatefulWidget {
  const KnowMeScreen({super.key, this.recorder, this.player});

  final Recorder? recorder;
  final ReplyPlayer? player;

  @override
  State<KnowMeScreen> createState() => _KnowMeScreenState();
}

class _KnowMeScreenState extends State<KnowMeScreen> {
  final _text = TextEditingController();
  late final VoiceRecorder? _voice = widget.recorder == null ? VoiceRecorder() : null;
  late final ReplyPlayer _player = widget.player ?? ReplyPlayer();

  ChatTurn? _turn;
  String? _threadId;
  bool _busy = false;
  bool _recording = false;
  bool _correcting = false;
  String? _error;

  /// The message being sent. Kept on failure, so a retry reuses its id and is never answered twice.
  ({String id, String action, String? button, String? text, RecordedAudio? audio})? _pending;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _send(action: 'start', button: 'profile'));
  }

  @override
  void dispose() {
    _text.dispose();
    _voice?.dispose();
    unawaited(_player.dispose());
    super.dispose();
  }

  Future<void> _send({String action = 'answer', String? button, String? text, RecordedAudio? audio}) async {
    _pending = (id: newMessageId(), action: action, button: button, text: text, audio: audio);
    await _flush();
  }

  Future<void> _flush() async {
    final p = _pending;
    if (p == null) return;
    final app = context.profileState;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final turn = await app.api.chatTurn(
        messageId: p.id,
        lang: app.lang,
        threadId: _threadId,
        action: p.action,
        button: p.button,
        text: p.text,
        audio: p.audio?.bytes,
        filename: p.audio?.filename ?? 'answer.m4a',
      );
      _pending = null;
      _text.clear();
      setState(() {
        _turn = turn;
        _threadId = turn.threadId;
        _correcting = false;
      });
      if (turn.replyAudioUrl != null) unawaited(_player.play(turn.replyAudioUrl!));
      if (turn.stage == 'saved') await app.refreshProfile();
    } on ApiException catch (e) {
      setState(() => _error = e.isNetwork
          ? app.l('No connection. Your answer is kept; tap "Try again".',
              'इंटरनेट नहीं है। आपका जवाब रखा है; "फिर कोशिश करें" दबाएँ।',
              'इंटरनेट नाही. तुमचे उत्तर ठेवले आहे; "पुन्हा प्रयत्न करा" दाबा.')
          : e.message);
      if (!e.isNetwork && e.status != 409 && e.status < 500) _pending = null;
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _toggleMic() async {
    if (_recording) {
      final audio = widget.recorder != null ? await widget.recorder!.stop() : await _voice!.stop();
      setState(() => _recording = false);
      if (audio != null) await _send(action: _correcting ? 'change' : 'answer', audio: audio);
      return;
    }
    await _player.stop();
    final ok = widget.recorder != null ? await widget.recorder!.start() : await _voice!.start();
    if (!mounted) return;
    final app = context.profileState;
    setState(() {
      _recording = ok;
      if (!ok) {
        _error = app.l('Microphone is not allowed. You can type instead.',
            'माइक की अनुमति नहीं है। आप लिख सकते हैं।', 'माइकची परवानगी नाही. तुम्ही लिहू शकता.');
      }
    });
  }

  void _sendTyped() {
    final text = _text.text.trim();
    if (text.isEmpty) return;
    unawaited(_send(action: _correcting ? 'change' : 'answer', text: text));
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final turn = _turn;
    return Scaffold(
      appBar: AppBar(title: Text(app.l('Know me', 'मुझे जानो', 'मला ओळखा'))),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(20),
          children: [
            if (turn?.asked != null && turn?.maxQuestions != null) ...[
              Text('${app.l('Question', 'सवाल', 'प्रश्न')} ${turn!.asked} / ${turn.maxQuestions}',
                  style: const TextStyle(color: K.muted)),
              const SizedBox(height: 6),
              LinearProgressIndicator(value: turn.asked! / turn.maxQuestions!, minHeight: 6),
              const SizedBox(height: 20),
            ],
            if (turn != null) _Bubble(text: turn.replyText, onReplay: turn.replyAudioUrl == null ? null : () => _player.play(turn.replyAudioUrl!)),
            if (turn == null && _busy) const Padding(padding: EdgeInsets.all(32), child: Center(child: CircularProgressIndicator())),
            const SizedBox(height: 20),
            if (_error != null) ...[
              Text(_error!, key: const Key('chat-error'), style: const TextStyle(color: K.red)),
              if (_pending != null)
                TextButton(
                  key: const Key('retry'),
                  onPressed: _busy ? null : _flush,
                  child: Text(app.l('Try again', 'फिर कोशिश करें', 'पुन्हा प्रयत्न करा')),
                ),
              const SizedBox(height: 12),
            ],
            if (turn != null) ..._actions(app, turn),
          ],
        ),
      ),
    );
  }

  List<Widget> _actions(ProfileState app, ChatTurn turn) {
    final l = app.l;
    switch (turn.stage) {
      case 'saved':
        return [
          if (turn.cards.isNotEmpty)
            FilledButton.icon(
              key: const Key('see-card'),
              icon: const Icon(Icons.badge_outlined),
              label: Text(l('See my Kaabil Card', 'मेरा काबिल कार्ड देखें', 'माझे काबिल कार्ड पहा')),
              onPressed: () => Navigator.of(context).pushReplacement(
                  MaterialPageRoute<void>(builder: (_) => CardScreen(card: turn.cards.first))),
            ),
        ];
      case 'alert':
        return [
          OutlinedButton(
            onPressed: () => Navigator.of(context).pop(),
            child: Text(l('Close', 'बंद करें', 'बंद करा')),
          ),
        ];
      case 'choose':
        return [
          FilledButton(
            key: const Key('choose-profile'),
            onPressed: _busy ? null : () => _send(action: 'start', button: 'profile'),
            child: Text(l('Know me', 'मुझे जानो', 'मला ओळखा')),
          ),
        ];
      case 'readback' when !_correcting:
        return [
          if (turn.readback != null && turn.readback != turn.replyText)
            Text(turn.readback!, style: const TextStyle(fontSize: 18)),
          const SizedBox(height: 16),
          Row(children: [
            Expanded(
              child: FilledButton(
                key: const Key('agree'),
                onPressed: _busy ? null : () => _send(action: 'agree'),
                child: Text(l('Yes, that is right', 'हाँ, सही है', 'हो, बरोबर आहे')),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: OutlinedButton(
                key: const Key('change'),
                onPressed: _busy ? null : () => setState(() => _correcting = true),
                child: Text(l('Change', 'बदलें', 'बदला')),
              ),
            ),
          ]),
        ];
      default:
        return [_answerBox(l)];
    }
  }

  Widget _answerBox(String Function(String, String, String) l) => Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (_correcting)
            Text(l('Say or type what to change.', 'बोलें या लिखें कि क्या बदलना है।', 'काय बदलायचे ते बोला किंवा लिहा.'),
                style: const TextStyle(color: K.muted)),
          const SizedBox(height: 8),
          Center(
            child: IconButton.filled(
              key: const Key('mic'),
              iconSize: 44,
              style: IconButton.styleFrom(
                  backgroundColor: _recording ? K.red : K.blue, minimumSize: const Size(88, 88)),
              tooltip: _recording ? l('Stop and send', 'रोकें और भेजें', 'थांबा आणि पाठवा') : l('Speak', 'बोलें', 'बोला'),
              icon: Icon(_recording ? Icons.stop : Icons.mic),
              onPressed: _busy ? null : _toggleMic,
            ),
          ),
          const SizedBox(height: 4),
          Center(
            child: Text(
              _recording
                  ? l('Listening... tap to send', 'सुन रहे हैं... भेजने के लिए दबाएँ', 'ऐकत आहे... पाठवण्यासाठी दाबा')
                  : l('Tap to speak (up to 30 seconds)', 'बोलने के लिए दबाएँ (30 सेकंड तक)', 'बोलण्यासाठी दाबा (30 सेकंदांपर्यंत)'),
              style: const TextStyle(color: K.muted),
            ),
          ),
          const SizedBox(height: 16),
          Row(children: [
            Expanded(
              child: TextField(
                key: const Key('answer'),
                controller: _text,
                enabled: !_busy && !_recording,
                maxLength: 2000,
                minLines: 1,
                maxLines: 4,
                onSubmitted: (_) => _sendTyped(),
                decoration: InputDecoration(hintText: l('Or type here', 'या यहाँ लिखें', 'किंवा इथे लिहा'), counterText: ''),
              ),
            ),
            IconButton(
              key: const Key('send'),
              icon: const Icon(Icons.send),
              onPressed: _busy || _recording ? null : _sendTyped,
            ),
          ]),
        ],
      );
}

class _Bubble extends StatelessWidget {
  const _Bubble({required this.text, this.onReplay});

  final String text;
  final VoidCallback? onReplay;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(color: K.blueTint, borderRadius: BorderRadius.circular(16)),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(child: Text(text, key: const Key('reply'), style: const TextStyle(fontSize: 20, height: 1.35))),
            if (onReplay != null)
              IconButton(key: const Key('replay'), icon: const Icon(Icons.volume_up), onPressed: onReplay),
          ],
        ),
      );
}
