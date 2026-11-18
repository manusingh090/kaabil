import 'dart:async';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/state.dart';
import '../../app/theme.dart';
import '../../platform/voice/voice.dart';
import '../../ui/widgets.dart';

const _maxTurns = 8;

/// Kahani: a short spoken conversation that becomes the student's profile (and Kaabil Card).
/// The phone records, the server transcribes and picks the next question, the phone speaks it.
class KahaniScreen extends StatefulWidget {
  const KahaniScreen({super.key});

  @override
  State<KahaniScreen> createState() => _KahaniScreenState();
}

class _KahaniScreenState extends State<KahaniScreen> with AppStateRef {
  List<KahaniTurn> _turns = [];
  KahaniStep? _step;
  Map<String, Skill> _skills = {};
  final Map<int, Duration> _voiceTurns = {};
  bool _recording = false;
  bool _busy = false;
  bool _finishing = false;
  String? _error;
  RecordedAudio? _unsent;
  Timer? _ticker;
  Duration _elapsed = Duration.zero;
  final _scroll = ScrollController();

  AppState get _app => context.appRead;
  int get _answered => _turns.where((t) => t.answer.trim().isNotEmpty).length;

  @override
  void initState() {
    super.initState();
    _turns = [..._app.kahaniDraft];
    unawaited(_loadSkills());
    if (_turns.isEmpty) {
      unawaited(_start());
    } else {
      final last = _turns.last;
      if (last.answer.isEmpty) WidgetsBinding.instance.addPostFrameCallback((_) => _app.say(last.question));
    }
  }

  Future<void> _loadSkills() async {
    try {
      final list = await _app.api.skills();
      if (mounted) setState(() => _skills = {for (final s in list) s.id: s});
    } on ApiException catch (_) {}
  }

  Future<void> _start() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final step = await _app.api.kahaniNext(lang: _app.lang);
      _apply(step, answer: null);
    } on ApiException catch (e) {
      setState(
        () => _error = e.isNetwork
            ? _app.t(
                'कहानी के लिए इंटरनेट चाहिए। जुड़ने पर फिर कोशिश करो।',
                'Kahani needs the internet. Try again when connected.',
              )
            : e.message,
      );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _apply(KahaniStep step, {required String? answer}) {
    final turns = [..._turns];
    if (answer != null && answer.isNotEmpty) {
      if (turns.isNotEmpty && turns.last.answer.isEmpty) {
        turns[turns.length - 1] = turns.last.withAnswer(answer);
      } else {
        turns.add(KahaniTurn(question: '', answer: answer));
      }
    }
    if (!step.done && step.question != null) turns.add(KahaniTurn(question: step.question!));
    setState(() {
      _turns = turns;
      _step = step;
    });
    unawaited(_app.saveKahaniDraft(turns));
    _scrollDown();
    if (step.done) {
      unawaited(_finish());
    } else if (step.question != null) {
      _app.say(step.question!);
    }
  }

  void _scrollDown() => WidgetsBinding.instance.addPostFrameCallback((_) {
    if (_scroll.hasClients) {
      _scroll.animateTo(_scroll.position.maxScrollExtent, duration: const Duration(milliseconds: 300), curve: Curves.easeOut);
    }
  });

  Future<void> _toggleMic() async {
    if (_recording) {
      _ticker?.cancel();
      setState(() => _recording = false);
      final audio = await _app.recorder.stop();
      if (audio != null) await _send(audio: audio);
      return;
    }
    await _app.speaker.stop();
    if (!await _app.recorder.start()) {
      if (!mounted) return;
      toast(context, _app.t('माइक की अनुमति नहीं मिली। लिखकर बताओ।', 'No microphone permission. Please type instead.'));
      return _type();
    }
    _elapsed = Duration.zero;
    _ticker = Timer.periodic(const Duration(seconds: 1), (_) => setState(() => _elapsed += const Duration(seconds: 1)));
    setState(() {
      _recording = true;
      _error = null;
    });
  }

  Future<void> _send({RecordedAudio? audio, String? text}) async {
    setState(() {
      _busy = true;
      _error = null;
      _unsent = null;
    });
    try {
      final step = await _app.api.kahaniNext(
        lang: _app.lang,
        history: _turns,
        answerText: text,
        audio: audio?.bytes,
        filename: audio?.filename ?? 'answer.m4a',
      );
      final answer = step.transcript.isNotEmpty ? step.transcript : (text ?? '');
      if (audio != null) {
        _voiceTurns[_turns.isNotEmpty && _turns.last.answer.isEmpty ? _turns.length - 1 : _turns.length] = audio.duration;
      }
      _apply(step, answer: answer);
    } on ApiException catch (e) {
      if (e.status == 503 && audio != null) {
        setState(
          () => _error = _app.t('आवाज़ अभी समझ नहीं पा रहे। लिखकर बताओ।', 'Voice is not available right now. Please type.'),
        );
        unawaited(_type());
      } else {
        setState(() {
          _unsent = audio;
          _error = e.isNetwork
              ? _app.t('भेज नहीं पाए। इंटरनेट देखो और फिर भेजो।', 'Could not send. Check the internet and resend.')
              : e.message;
        });
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _type() async {
    final ctrl = TextEditingController();
    final text = await showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => Padding(
        padding: EdgeInsets.fromLTRB(20, 0, 20, 20 + MediaQuery.viewInsetsOf(context).bottom),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(_turns.lastOrNull?.question ?? '', style: const TextStyle(fontWeight: FontWeight.w600)),
            const SizedBox(height: 12),
            TextField(
              controller: ctrl,
              autofocus: true,
              minLines: 2,
              maxLines: 5,
              decoration: InputDecoration(hintText: _app.t('यहाँ लिखो…', 'Write here…')),
            ),
            const SizedBox(height: 12),
            BigButton(label: _app.bi('भेजें', 'Send'), onPressed: () => Navigator.pop(context, ctrl.text)),
          ],
        ),
      ),
    );
    if (text != null && text.trim().isNotEmpty) await _send(text: text.trim());
  }

  /// Turns the answers into a profile (skills with quotes, interests) and opens the Kaabil Card.
  Future<void> _finish() async {
    final answers = _turns.map((t) => t.answer).where((a) => a.trim().isNotEmpty).toList();
    if (answers.isEmpty) {
      context.go('/');
      return;
    }
    setState(() {
      _finishing = true;
      _error = null;
    });
    try {
      await _app.api.extractProfile(answers, lang: _app.lang);
      await _app.saveKahaniDraft(const []);
      if (mounted) context.go('/card');
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _finishing = false);
    }
  }

  Future<void> _restart() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(_app.bi('नई शुरुआत?', 'Start over?')),
        content: Text(_app.t('अब तक के जवाब इस फ़ोन से हट जाएँगे।', 'The answers so far will be removed from this phone.')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: Text(_app.t('नहीं', 'No'))),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: Text(_app.t('हाँ', 'Yes'))),
        ],
      ),
    );
    if (ok != true) return;
    await _app.saveKahaniDraft(const []);
    setState(() {
      _turns = [];
      _step = null;
      _voiceTurns.clear();
    });
    await _start();
  }

  @override
  void dispose() {
    _ticker?.cancel();
    if (_recording) appState.recorder.cancel();
    appState.speaker.stop();
    _scroll.dispose();
    super.dispose();
  }

  List<String> _knownChips(AppState app) {
    final chips = <String>[];
    for (final s in _step?.skills ?? const <KnownSkill>[]) {
      final skill = _skills[s.skillId];
      final name = skill == null
          ? s.skillId.replaceAll('_', ' ')
          : (app.hindi && skill.nameHi.isNotEmpty ? skill.nameHi : skill.nameEn);
      if (!chips.contains(name)) chips.add(name);
    }
    for (final e in (_step?.facts ?? const <String, String>{}).entries) {
      if (e.value.trim().isEmpty) continue;
      chips.add(e.key == 'class' ? app.t('कक्षा ${e.value}', 'Class ${e.value}') : e.value);
    }
    return chips.take(8).toList();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final chips = _knownChips(app);
    final progress = (_answered / _maxTurns).clamp(0.0, 1.0);
    final lastQuestionIndex = _turns.lastIndexWhere((t) => t.question.isNotEmpty);
    return Scaffold(
      body: SafeArea(
        child: PhoneColumn(
          child: Column(
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 16, 20, 12),
                child: Column(
                  children: [
                    Row(
                      children: [
                        const BackCircle(),
                        const SizedBox(width: 10),
                        Expanded(
                          child: ScreenTitle(
                            title: app.t('मेरी कहानी', 'My story'),
                            subtitle: app.t('Kahani · अपने बारे में बताओ', 'Kahani · tell us about you'),
                            size: 22,
                          ),
                        ),
                        Text(
                          '${_answered.clamp(0, _maxTurns)} / $_maxTurns',
                          style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700, color: K.peachInk),
                        ),
                        PopupMenuButton<String>(
                          onSelected: (_) => _restart(),
                          itemBuilder: (_) => [PopupMenuItem(value: 'restart', child: Text(app.bi('नई शुरुआत', 'Start over')))],
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    ClipRRect(
                      borderRadius: BorderRadius.circular(4),
                      child: LinearProgressIndicator(value: progress, minHeight: 8, color: K.saffron, backgroundColor: K.track),
                    ),
                  ],
                ),
              ),
              Expanded(
                child: ListView(
                  controller: _scroll,
                  padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 4),
                  children: [
                    for (var i = 0; i < _turns.length; i++) ...[
                      if (_turns[i].question.isNotEmpty)
                        _QuestionBubble(
                          text: _turns[i].question,
                          onReplay: i == lastQuestionIndex ? () => app.say(_turns[i].question) : null,
                        ),
                      if (_turns[i].answer.isNotEmpty) _AnswerBubble(text: _turns[i].answer, voice: _voiceTurns[i]),
                    ],
                    if (_busy && _turns.isEmpty)
                      const Padding(
                        padding: EdgeInsets.all(32),
                        child: Center(child: CircularProgressIndicator()),
                      ),
                    if (_finishing)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 16),
                        child: Row(
                          children: [
                            const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2.5)),
                            const SizedBox(width: 12),
                            Expanded(child: Text(app.bi('तुम्हारा Kaabil Card बन रहा है…', 'Making your Kaabil Card…'))),
                          ],
                        ),
                      ),
                    if (chips.isNotEmpty) ...[
                      const SizedBox(height: 6),
                      Text(app.bi('अब तक पता चला', 'So far we know'), style: K.tiny),
                      const SizedBox(height: 8),
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: [for (final c in chips) Pill(c, bg: K.peach, fg: K.peachDeep)],
                      ),
                    ],
                    if (_error != null)
                      Padding(
                        padding: const EdgeInsets.only(top: 14),
                        child: KCard(
                          color: K.amberTint,
                          border: null,
                          child: Row(
                            children: [
                              const Icon(Icons.info_rounded, color: K.amber),
                              const SizedBox(width: 10),
                              Expanded(
                                child: Text(_error!, style: const TextStyle(color: K.amberInk)),
                              ),
                              if (_unsent != null)
                                TextButton(
                                  onPressed: () => _send(audio: _unsent),
                                  child: Text(app.t('फिर भेजें', 'Resend')),
                                )
                              else if (_turns.isEmpty)
                                TextButton(onPressed: _start, child: Text(app.t('फिर से', 'Retry'))),
                            ],
                          ),
                        ),
                      ),
                    const SizedBox(height: 12),
                  ],
                ),
              ),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.fromLTRB(20, 16, 20, 20),
                decoration: const BoxDecoration(
                  color: K.surface,
                  border: Border(top: BorderSide(color: K.line)),
                  borderRadius: BorderRadius.vertical(top: Radius.circular(28)),
                ),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    if (_recording) ...[
                      Waveform(bars: 24, width: 4, maxHeight: 32, level: app.recorder.level),
                      const SizedBox(height: 6),
                      Text(
                        app.t('रिकॉर्ड हो रहा है… ${_fmt(_elapsed)}', 'Recording… ${_fmt(_elapsed)}'),
                        style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: K.peachInk),
                      ),
                    ] else
                      Text(
                        _busy
                            ? (_turns.isEmpty
                                  ? app.bi('शुरू कर रहे हैं…', 'Starting…')
                                  : app.bi('सुन रहे हैं…', 'Listening to your answer…'))
                            : app.bi('दबाकर बोलें', 'Tap to speak'),
                        style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
                      ),
                    const SizedBox(height: 10),
                    MicButton(recording: _recording, busy: _busy || _finishing, onTap: _turns.isEmpty ? null : _toggleMic),
                    const SizedBox(height: 10),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Flexible(
                          child: OutlinedButton(
                            onPressed: _busy || _recording || _turns.isEmpty ? null : _type,
                            child: Text(app.bi('लिखकर बताएँ', 'Type'), textAlign: TextAlign.center),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Flexible(
                          child: OutlinedButton(
                            onPressed: _busy || _recording || _finishing ? null : _finish,
                            child: Text(
                              _answered > 0 ? app.bi('कार्ड बनाओ', 'Make my card') : app.bi('आगे', 'Skip'),
                              textAlign: TextAlign.center,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  static String _fmt(Duration d) => '${d.inMinutes}:${(d.inSeconds % 60).toString().padLeft(2, '0')}';
}

class _QuestionBubble extends StatelessWidget {
  const _QuestionBubble({required this.text, this.onReplay});

  final String text;
  final VoidCallback? onReplay;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 14),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        Container(
          width: 40,
          height: 40,
          alignment: Alignment.center,
          decoration: const BoxDecoration(color: K.blue, shape: BoxShape.circle),
          child: Text('K', style: K.display(18, color: Colors.white, height: 1)),
        ),
        const SizedBox(width: 10),
        Flexible(
          child: Container(
            constraints: const BoxConstraints(maxWidth: 280),
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
            decoration: BoxDecoration(
              color: K.surface,
              border: Border.all(color: K.line),
              borderRadius: const BorderRadius.only(
                topLeft: Radius.circular(18),
                topRight: Radius.circular(18),
                bottomRight: Radius.circular(18),
                bottomLeft: Radius.circular(4),
              ),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(text, style: const TextStyle(fontSize: 15)),
                if (onReplay != null) ...[
                  const SizedBox(height: 8),
                  OutlinedButton.icon(
                    onPressed: onReplay,
                    style: OutlinedButton.styleFrom(
                      minimumSize: const Size(0, 36),
                      backgroundColor: K.bg,
                      foregroundColor: K.blue,
                      padding: const EdgeInsets.symmetric(horizontal: 12),
                    ),
                    icon: const Icon(Icons.replay_rounded, size: 16),
                    label: Text(context.app.bi('फिर से सुनें', 'Replay'), style: const TextStyle(fontSize: 13)),
                  ),
                ],
              ],
            ),
          ),
        ),
      ],
    ),
  );
}

class _AnswerBubble extends StatelessWidget {
  const _AnswerBubble({required this.text, this.voice});

  final String text;
  final Duration? voice;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 14),
    child: Align(
      alignment: Alignment.centerRight,
      child: Container(
        constraints: const BoxConstraints(maxWidth: 260),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        decoration: const BoxDecoration(
          color: K.blue,
          borderRadius: BorderRadius.only(
            topLeft: Radius.circular(18),
            topRight: Radius.circular(18),
            bottomLeft: Radius.circular(18),
            bottomRight: Radius.circular(4),
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (voice != null)
              Row(
                children: [
                  const Icon(Icons.graphic_eq_rounded, color: Colors.white, size: 18),
                  const SizedBox(width: 8),
                  Waveform(bars: 16, seed: text.length, color: const Color(0xFFAFC4EC), maxHeight: 22),
                  const SizedBox(width: 8),
                  Text(
                    '${voice!.inMinutes}:${(voice!.inSeconds % 60).toString().padLeft(2, '0')}',
                    style: const TextStyle(color: Colors.white, fontSize: 12),
                  ),
                ],
              ),
            if (voice != null) const SizedBox(height: 6),
            Text('"$text"', style: TextStyle(color: Colors.white.withValues(alpha: .92), fontSize: 13)),
          ],
        ),
      ),
    ),
  );
}
