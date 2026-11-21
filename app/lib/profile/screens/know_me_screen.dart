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
import '../ui.dart';
import 'card_screen.dart';
import 'career_screens.dart';
import 'money_screens.dart';

/// Records an answer and returns the audio. Swappable in tests.
typedef Recorder = ({Future<bool> Function() start, Future<RecordedAudio?> Function() stop});

/// One bubble in the conversation: Kaabil's question or the student's answer.
typedef _Line = ({bool kaabil, String text, String? audioUrl});

/// The chat with Kaabil, for "Know me" ([workflow] profile) and "Plan my path" ([workflow] career).
///
/// Know me: Kaabil asks what the student studies, then up to five questions about daily life, reads
/// the profile back, and saves it. Plan my path: Kaabil asks only what it still needs (stream, age,
/// how far the student can go), reads it back, then shows the paths.
///
/// The screen follows the `stage` in each reply: interview / career_questions (question + mic or
/// typing), readback / career_readback (summary with Yes / Change), saved (the Kaabil Card),
/// career_results (the paths), choose (Know me first), alert (calm message, no more questions).
class KnowMeScreen extends StatefulWidget {
  const KnowMeScreen({super.key, this.recorder, this.player, this.workflow = 'profile'});

  final Recorder? recorder;
  final ReplyPlayer? player;

  /// profile (Know me) or career (Plan my path).
  final String workflow;

  @override
  State<KnowMeScreen> createState() => _KnowMeScreenState();
}

class _KnowMeScreenState extends State<KnowMeScreen> {
  final _text = TextEditingController();
  final _scroll = ScrollController();
  late final VoiceRecorder? _voice = widget.recorder == null ? VoiceRecorder() : null;
  late final ReplyPlayer _player = widget.player ?? ReplyPlayer();

  final _lines = <_Line>[];
  ChatTurn? _turn;
  String? _threadId;
  bool _busy = false;
  bool _recording = false;
  bool _correcting = false;
  bool _typing = false;

  /// The browser would not play the latest reply by itself; the "Listen" button is highlighted.
  bool _audioBlocked = false;
  String? _error;

  /// The message being sent. Kept on failure, so a retry reuses its id and is never answered twice.
  ({String id, String action, String? button, String? text, RecordedAudio? audio, ChoiceData? choice})? _pending;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _send(action: 'start', button: widget.workflow));
  }

  @override
  void dispose() {
    _text.dispose();
    _scroll.dispose();
    _voice?.dispose();
    unawaited(_player.dispose());
    super.dispose();
  }

  Future<void> _send({
    String action = 'answer',
    String? button,
    String? text,
    RecordedAudio? audio,
    ChoiceData? choice,
  }) async {
    _pending = (id: newMessageId(), action: action, button: button, text: text, audio: audio, choice: choice);
    _scrollDown();
    await _flush();
  }

  Future<void> _flush() async {
    final p = _pending;
    if (p == null) return;
    _player.unlock(); // still inside the student's tap, so the reply may play when it arrives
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
        choice: p.choice?.id,
        audio: p.audio?.bytes,
        filename: p.audio?.filename ?? 'answer.m4a',
      );
      _pending = null;
      _text.clear();
      setState(() {
        final said = _said(app, p.text, p.audio, p.choice);
        if (said != null) _lines.add((kaabil: false, text: said, audioUrl: null));
        if (_turn?.stage == 'eligibility_consent' && p.text == null) {
          _lines.add((
            kaabil: false,
            text: p.action == 'agree' ? app.l('Yes, ask me', 'हाँ, पूछिए', 'हो, विचारा') : app.l('No', 'नहीं', 'नाही'),
            audioUrl: null,
          ));
        } else if (p.action == 'agree') {
          _lines.add((
            kaabil: false,
            text: app.l('Yes, that is right', 'हाँ, सही है', 'हो, बरोबर आहे'),
            audioUrl: null,
          ));
        } else if (p.action == 'change' && said == null) {
          _lines.add((kaabil: false, text: app.l('Change', 'बदलें', 'बदला'), audioUrl: null));
        }
        _lines.add((kaabil: true, text: turn.replyText, audioUrl: turn.replyAudioUrl));
        _turn = turn;
        _threadId = turn.threadId;
        _correcting = false;
        _typing = false;
      });
      _scrollDown();
      if (turn.replyAudioUrl != null) unawaited(_playReply(turn.replyAudioUrl!));
      if (turn.stage == 'saved') await app.refreshProfile();
      if (turn.stage == 'eligibility_results') {
        await app.refreshProfile(); // agreed facts were saved on the profile
        await app.refreshEligibility();
      }
      if (turn.stage == 'career_results') {
        await app.refreshProfile(); // Plan my path may have saved class or place on the card
        await app.refreshCareerPlan();
      }
    } on ApiException catch (e) {
      setState(
        () => _error = e.isNetwork
            ? app.l(
                'No connection. Your answer is kept; tap "Try again".',
                'इंटरनेट नहीं है। आपका जवाब रखा है; "फिर कोशिश करें" दबाएँ।',
                'इंटरनेट नाही. तुमचे उत्तर ठेवले आहे; "पुन्हा प्रयत्न करा" दाबा.',
              )
            : e.message,
      );
      if (!e.isNetwork && e.status != 409 && e.status < 500) {
        // Not worth retrying: give the typed words back so they can be fixed and sent again.
        _pending = null;
        if (p.text != null) _text.text = p.text!;
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _playReply(String url) async {
    final ok = await _player.play(url);
    if (mounted && _audioBlocked == ok) setState(() => _audioBlocked = !ok);
  }

  /// Plan my path is choosing and explaining paths (the longest wait in the app), not just listening.
  /// Plan my path and Find money's longer waits: say what is happening and about how long it takes.
  _Wait get _wait {
    if (widget.workflow == 'career' && (_pending?.action == 'agree' || _turn?.stage == 'career_results')) {
      return _Wait.plan;
    }
    if (widget.workflow == 'eligibility' &&
        ((_pending?.action == 'agree' && _turn?.stage == 'eligibility_readback') ||
            _turn?.stage == 'eligibility_results')) {
      return _Wait.money;
    }
    return _Wait.listening;
  }

  /// What the student said in the message still being sent (or waiting for "Try again"), shown faded.
  String? _waitingAnswer(ProfileState app) {
    final p = _pending;
    if (p == null) return null;
    return _said(app, p.text, p.audio, p.choice);
  }

  /// The student's side of the chat for one answer: typed words, "Voice answer" or the tapped choice.
  String? _said(ProfileState app, String? text, RecordedAudio? audio, ChoiceData? choice) =>
      text ?? choice?.label ?? (audio != null ? app.l('Voice answer', 'बोलकर जवाब', 'बोलून उत्तर') : null);

  void _scrollDown() => WidgetsBinding.instance.addPostFrameCallback((_) {
    if (_scroll.hasClients) {
      unawaited(
        _scroll.animateTo(
          _scroll.position.maxScrollExtent,
          duration: const Duration(milliseconds: 250),
          curve: Curves.easeOut,
        ),
      );
    }
  });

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
        _typing = true;
        _error = app.l(
          'Microphone is not allowed. You can type instead.',
          'माइक की अनुमति नहीं है। आप लिख सकते हैं।',
          'माइकची परवानगी नाही. तुम्ही लिहू शकता.',
        );
      }
    });
  }

  void _sendTyped() {
    final text = _text.text.trim();
    if (text.isEmpty) return;
    _text.clear();
    unawaited(_send(action: _correcting ? 'change' : 'answer', text: text));
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final turn = _turn;
    final asked = turn?.asked;
    final max = turn?.maxQuestions;
    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: Column(
              children: [
                ScreenHeader(
                  en: switch (widget.workflow) {
                    'career' => 'Plan my path',
                    'eligibility' => 'Find money',
                    _ => 'Know me',
                  },
                  hi: switch (widget.workflow) {
                    'career' => 'मेरा रास्ता',
                    'eligibility' => 'पैसा ढूँढो',
                    _ => 'मुझे जानो',
                  },
                  mr: switch (widget.workflow) {
                    'career' => 'माझा मार्ग',
                    'eligibility' => 'पैसे शोधा',
                    _ => 'मला ओळखा',
                  },
                  trailing: asked != null && max != null && asked > 0
                      ? Text(
                          '${app.l('Question', 'सवाल', 'प्रश्न')} $asked / $max',
                          key: const Key('progress-text'),
                          style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700, color: K.peachInk),
                        )
                      : null,
                  below: asked != null && max != null && asked > 0
                      ? ClipRRect(
                          borderRadius: BorderRadius.circular(4),
                          child: LinearProgressIndicator(
                            value: asked / max,
                            minHeight: 8,
                            color: K.saffron,
                            backgroundColor: K.track,
                          ),
                        )
                      : null,
                ),
                Expanded(
                  child: ListView(
                    controller: _scroll,
                    padding: const EdgeInsets.fromLTRB(20, 4, 20, 16),
                    children: [
                      for (final (i, line) in _lines.indexed) ...[
                        line.kaabil
                            ? _KaabilBubble(
                                text: line.text,
                                latest: i == _lines.length - 1,
                                audioBlocked: _audioBlocked,
                                onReplay: line.audioUrl == null ? null : () => _playReply(line.audioUrl!),
                              )
                            : _StudentBubble(text: line.text),
                        const SizedBox(height: 14),
                      ],
                      if (turn?.stage == 'readback' && turn!.readback != null && turn.readback != turn.replyText) ...[
                        _Summary(text: turn.readback!),
                        const SizedBox(height: 14),
                      ],
                      if (_waitingAnswer(app) case final said?) ...[
                        Opacity(opacity: .6, child: _StudentBubble(text: said)),
                        const SizedBox(height: 14),
                      ],
                      if (_busy) _Thinking(wait: _wait),
                    ],
                  ),
                ),
                _Footer(
                  children: [
                    if (_error != null) ...[
                      Text(
                        _error!,
                        key: const Key('chat-error'),
                        textAlign: TextAlign.center,
                        style: const TextStyle(color: K.red),
                      ),
                      if (_pending != null)
                        TextButton(
                          key: const Key('retry'),
                          onPressed: _busy ? null : _flush,
                          child: Text(app.l('Try again', 'फिर कोशिश करें', 'पुन्हा प्रयत्न करा')),
                        ),
                      const SizedBox(height: 8),
                    ],
                    if (turn != null) ..._actions(app, turn),
                  ],
                ),
              ],
            ),
          ),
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
              onPressed: () => Navigator.of(
                context,
              ).pushReplacement(MaterialPageRoute<void>(builder: (_) => CardScreen(card: turn.cards.first))),
            ),
        ];
      case 'eligibility_results':
        return [
          FilledButton.icon(
            key: const Key('see-schemes'),
            icon: const Icon(Icons.currency_rupee),
            label: Text(l('See my scholarships', 'मेरी छात्रवृत्तियाँ देखें', 'माझ्या शिष्यवृत्ती पहा')),
            onPressed: () => Navigator.of(
              context,
            ).pushReplacement(MaterialPageRoute<void>(builder: (_) => const MoneyResultsScreen())),
          ),
        ];
      case 'eligibility_consent':
        return [
          Text(
            l(
              'Private details stay private and you can skip any of them.',
              'निजी जानकारी निजी रहती है, और आप कोई भी छोड़ सकते हैं।',
              'खाजगी माहिती खाजगी राहते, आणि तुम्ही कोणतीही वगळू शकता.',
            ),
            textAlign: TextAlign.center,
            style: const TextStyle(color: K.muted),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: OutlinedButton(
                  key: const Key('consent-no'),
                  style: OutlinedButton.styleFrom(minimumSize: const Size(44, 52)),
                  onPressed: _busy ? null : () => _send(action: 'change'),
                  child: Text(l('No', 'नहीं', 'नाही')),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                flex: 2,
                child: FilledButton.icon(
                  key: const Key('consent-yes'),
                  icon: const Icon(Icons.check),
                  onPressed: _busy ? null : () => _send(action: 'agree'),
                  label: Text(l('Yes, ask me', 'हाँ, पूछिए', 'हो, विचारा')),
                ),
              ),
            ],
          ),
        ];
      case 'career_results':
        return [
          FilledButton.icon(
            key: const Key('see-paths'),
            icon: const Icon(Icons.map_outlined),
            label: Text(l('See my paths', 'मेरे रास्ते देखें', 'माझे मार्ग पहा')),
            onPressed: () => Navigator.of(
              context,
            ).pushReplacement(MaterialPageRoute<void>(builder: (_) => const CareerResultsScreen())),
          ),
        ];
      case 'alert':
        return [
          OutlinedButton(onPressed: () => Navigator.of(context).pop(), child: Text(l('Close', 'बंद करें', 'बंद करा'))),
        ];
      case 'choose':
        return [
          FilledButton(
            key: const Key('choose-profile'),
            // Plan my path needs a saved profile: open Know me in its own screen.
            onPressed: _busy
                ? null
                : widget.workflow != 'profile'
                ? () => Navigator.of(
                    context,
                  ).pushReplacement(MaterialPageRoute<void>(builder: (_) => KnowMeScreen(player: widget.player)))
                : () => _send(action: 'start', button: 'profile'),
            child: Text(l('Know me', 'मुझे जानो', 'मला ओळखा')),
          ),
        ];
      case 'readback' || 'career_readback' || 'eligibility_readback' when !_correcting:
        return [
          Row(
            children: [
              Expanded(
                child: OutlinedButton(
                  key: const Key('change'),
                  style: OutlinedButton.styleFrom(minimumSize: const Size(44, 52)),
                  // Find money answers are mostly taps: Change asks the questions again.
                  onPressed: _busy
                      ? null
                      : turn.stage == 'eligibility_readback'
                      ? () => _send(action: 'change')
                      : () => setState(() => _correcting = true),
                  child: Text(l('Change', 'बदलें', 'बदला')),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                flex: 2,
                child: FilledButton.icon(
                  key: const Key('agree'),
                  icon: const Icon(Icons.check),
                  onPressed: _busy ? null : () => _send(action: 'agree'),
                  label: Text(l('Yes, that is right', 'हाँ, सही है', 'हो, बरोबर आहे')),
                ),
              ),
            ],
          ),
        ];
      default:
        return [
          if (turn.choices.isNotEmpty) _choices(turn.choices),
          // Questions with real options are answered by tapping; number questions also take words.
          if (turn.choices.every((c) => c.id == 'skip')) ...[
            if (turn.choices.isNotEmpty) const SizedBox(height: 10),
            ..._answerBox(app),
          ],
        ];
    }
  }

  /// Tap answers for a Find money question, two to a row.
  Widget _choices(List<ChoiceData> choices) => Wrap(
    spacing: 10,
    runSpacing: 10,
    alignment: WrapAlignment.center,
    children: [
      for (final c in choices)
        SizedBox(
          width: 200,
          child: c.id == 'skip'
              ? OutlinedButton(
                  key: Key('choice-${c.id}'),
                  style: OutlinedButton.styleFrom(minimumSize: const Size(44, 52)),
                  onPressed: _busy ? null : () => _send(choice: c),
                  child: Text(c.label, textAlign: TextAlign.center),
                )
              : FilledButton(
                  key: Key('choice-${c.id}'),
                  style: FilledButton.styleFrom(minimumSize: const Size(44, 52)),
                  onPressed: _busy ? null : () => _send(choice: c),
                  child: Text(c.label, textAlign: TextAlign.center),
                ),
        ),
    ],
  );

  List<Widget> _answerBox(ProfileState app) {
    final l = app.l;
    final hint = _recording
        ? l('Listening... tap to send', 'सुन रहे हैं... भेजने के लिए दबाएँ', 'ऐकत आहे... पाठवण्यासाठी दाबा')
        : _correcting
        ? l('Say or type what to change', 'बोलें या लिखें कि क्या बदलना है', 'काय बदलायचे ते बोला किंवा लिहा')
        : l('Tap to speak (up to 30 seconds)', 'दबाकर बोलें (30 सेकंड तक)', 'दाबून बोला (30 सेकंदांपर्यंत)');
    return [
      Text(
        hint,
        textAlign: TextAlign.center,
        style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: _recording ? K.red : K.peachInk),
      ),
      const SizedBox(height: 10),
      Center(
        child: MicButton(
          key: const Key('mic'),
          recording: _recording,
          tooltip: _recording ? l('Stop and send', 'रोकें और भेजें', 'थांबा आणि पाठवा') : l('Speak', 'बोलें', 'बोला'),
          onPressed: _busy ? null : _toggleMic,
        ),
      ),
      const SizedBox(height: 8),
      if (_typing)
        Row(
          children: [
            Expanded(
              child: TextField(
                key: const Key('answer'),
                controller: _text,
                autofocus: true,
                enabled: !_busy && !_recording,
                maxLength: 2000,
                minLines: 1,
                maxLines: 4,
                onSubmitted: (_) => _sendTyped(),
                decoration: InputDecoration(hintText: l('Type here', 'यहाँ लिखें', 'इथे लिहा'), counterText: ''),
              ),
            ),
            const SizedBox(width: 8),
            IconButton.filled(
              key: const Key('send'),
              tooltip: l('Send', 'भेजें', 'पाठवा'),
              style: IconButton.styleFrom(fixedSize: const Size(52, 52)),
              icon: const Icon(Icons.send),
              onPressed: _busy || _recording ? null : _sendTyped,
            ),
          ],
        )
      else
        Center(
          child: TextButton.icon(
            key: const Key('type'),
            icon: const Icon(Icons.keyboard_outlined),
            onPressed: _recording ? null : () => setState(() => _typing = true),
            label: Text(l('Type instead', 'लिखकर बताएँ', 'लिहून सांगा') + (app.lang == 'en' ? '' : ' · Type')),
          ),
        ),
    ];
  }
}

/// Kaabil's message: blue "K" avatar and a white bubble. The latest one has a replay button.
class _KaabilBubble extends StatelessWidget {
  const _KaabilBubble({required this.text, required this.latest, this.audioBlocked = false, this.onReplay});

  final String text;
  final bool latest;
  final bool audioBlocked;
  final VoidCallback? onReplay;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        Container(
          width: 40,
          height: 40,
          alignment: Alignment.center,
          decoration: const BoxDecoration(color: K.blue, shape: BoxShape.circle),
          child: Text('K', style: K.display(18, color: K.surface, height: 1)),
        ),
        const SizedBox(width: 10),
        Flexible(
          child: Container(
            padding: const EdgeInsets.fromLTRB(14, 10, 14, 10),
            decoration: const BoxDecoration(
              color: K.surface,
              border: Border.fromBorderSide(BorderSide(color: K.line)),
              borderRadius: BorderRadius.only(
                topLeft: Radius.circular(18),
                topRight: Radius.circular(18),
                bottomRight: Radius.circular(18),
                bottomLeft: Radius.circular(4),
              ),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(text, key: latest ? const Key('reply') : null, style: const TextStyle(fontSize: 17, height: 1.4)),
                if (latest && onReplay != null) ...[
                  const SizedBox(height: 8),
                  OutlinedButton.icon(
                    key: const Key('replay'),
                    style: OutlinedButton.styleFrom(
                      minimumSize: const Size(44, 36),
                      backgroundColor: audioBlocked ? K.saffron : K.bg,
                      foregroundColor: audioBlocked ? K.ink : K.blue,
                    ),
                    icon: const Icon(Icons.volume_up, size: 18),
                    label: Text(
                      audioBlocked
                          ? app.l('Tap to listen', 'सुनने के लिए दबाएँ', 'ऐकण्यासाठी दाबा')
                          : app.l('Listen again', 'फिर से सुनें', 'पुन्हा ऐका'),
                    ),
                    onPressed: onReplay,
                  ),
                ],
              ],
            ),
          ),
        ),
        const SizedBox(width: 40),
      ],
    );
  }
}

/// The student's answer: a blue bubble on the right.
class _StudentBubble extends StatelessWidget {
  const _StudentBubble({required this.text});

  final String text;

  @override
  Widget build(BuildContext context) => Row(
    children: [
      const SizedBox(width: 60),
      Expanded(
        child: Align(
          alignment: Alignment.centerRight,
          child: Container(
            padding: const EdgeInsets.fromLTRB(14, 10, 14, 10),
            decoration: const BoxDecoration(
              color: K.blue,
              borderRadius: BorderRadius.only(
                topLeft: Radius.circular(18),
                topRight: Radius.circular(18),
                bottomLeft: Radius.circular(18),
                bottomRight: Radius.circular(4),
              ),
            ),
            child: Text(text, style: const TextStyle(fontSize: 16, color: K.surface, height: 1.4)),
          ),
        ),
      ),
    ],
  );
}

/// The read-back summary to agree with.
class _Summary extends StatelessWidget {
  const _Summary({required this.text});

  final String text;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(color: K.peach, borderRadius: BorderRadius.circular(18)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            app.l('About you', 'आपके बारे में', 'तुमच्याबद्दल'),
            style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: K.peachInk),
          ),
          const SizedBox(height: 6),
          Text(
            text,
            key: const Key('readback'),
            style: const TextStyle(fontSize: 17, height: 1.4, color: K.ink),
          ),
        ],
      ),
    );
  }
}

enum _Wait { listening, plan, money }

class _Thinking extends StatelessWidget {
  const _Thinking({this.wait = _Wait.listening});

  final _Wait wait;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final makingPlan = wait != _Wait.listening;
    final text = switch (wait) {
      _Wait.plan => app.l(
        'Choosing paths for you and explaining each one. This takes about 20 seconds.',
        'आपके लिए रास्ते चुने जा रहे हैं और हर एक समझाया जा रहा है। लगभग 20 सेकंड लगेंगे।',
        'तुमच्यासाठी मार्ग निवडले जात आहेत आणि प्रत्येक समजावला जात आहे. सुमारे 20 सेकंद लागतील.',
      ),
      _Wait.money => app.l(
        'Checking every scholarship against its official rules. This takes about 30 seconds.',
        'हर छात्रवृत्ति को उसके सरकारी नियमों से जाँचा जा रहा है। लगभग 30 सेकंड लगेंगे।',
        'प्रत्येक शिष्यवृत्ती तिच्या अधिकृत नियमांनुसार तपासली जात आहे. सुमारे 30 सेकंद लागतील.',
      ),
      _Wait.listening => app.l('Kaabil is listening...', 'काबिल सुन रहा है...', 'काबिल ऐकत आहे...'),
    };
    return Row(
      key: Key(switch (wait) {
        _Wait.plan => 'making-plan',
        _Wait.money => 'checking-schemes',
        _Wait.listening => 'thinking',
      }),
      children: [
        const SizedBox(width: 50),
        const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2.5)),
        const SizedBox(width: 10),
        Flexible(
          child: Text(
            text,
            style: TextStyle(color: makingPlan ? K.ink : K.muted, fontSize: makingPlan ? 15 : 14),
          ),
        ),
      ],
    );
  }
}

/// White sheet at the bottom with the mic, typing, or the read-back buttons.
class _Footer extends StatelessWidget {
  const _Footer({required this.children});

  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    if (children.isEmpty) return const SizedBox.shrink();
    return Container(
      width: double.infinity,
      padding: EdgeInsets.fromLTRB(20, 16, 20, 16 + MediaQuery.paddingOf(context).bottom),
      decoration: const BoxDecoration(
        color: K.surface,
        border: Border(top: BorderSide(color: K.line)),
        borderRadius: BorderRadius.vertical(top: Radius.circular(28)),
      ),
      child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: children),
    );
  }
}
