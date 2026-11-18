// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/state.dart';
import '../../app/theme.dart';
import '../../ui/widgets.dart';

/// "Ask your future self": a grounded answer about one career (every sentence cites a catalog record,
/// otherwise the honest "not sure, ask your teacher" line).
Future<void> showFutureSelf(BuildContext context, CareerCard career, String name) => showModalBottomSheet<void>(
  context: context,
  isScrollControlled: true,
  showDragHandle: true,
  builder: (_) => _FutureSelfSheet(career: career, name: name),
);

class _FutureSelfSheet extends StatefulWidget {
  const _FutureSelfSheet({required this.career, required this.name});

  final CareerCard career;
  final String name;

  @override
  State<_FutureSelfSheet> createState() => _FutureSelfSheetState();
}

class _FutureSelfSheetState extends State<_FutureSelfSheet> with AppStateRef {
  final _q = TextEditingController();
  FutureSelfAnswer? _answer;
  bool _busy = false;
  bool _recording = false;
  String? _error;

  Future<void> _ask([String? text]) async {
    final app = context.appRead;
    final question = (text ?? _q.text).trim();
    if (question.isEmpty) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final a = await app.api.askFutureSelf(widget.career.id, question, lang: app.lang);
      setState(() => _answer = a);
      app.say(a.text);
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _mic() async {
    final app = context.appRead;
    if (_recording) {
      setState(() => _recording = false);
      final audio = await app.recorder.stop();
      if (audio == null) return;
      setState(() => _busy = true);
      try {
        final text = await app.api.transcribe(audio.bytes, lang: app.lang, filename: audio.filename);
        _q.text = text;
        await _ask(text);
      } on ApiException catch (_) {
        setState(() => _error = app.t('आवाज़ अभी नहीं समझ पाए, लिखकर पूछो', 'Voice not available, please type'));
      } finally {
        if (mounted) setState(() => _busy = false);
      }
      return;
    }
    if (await app.recorder.start()) setState(() => _recording = true);
  }

  @override
  void dispose() {
    if (_recording) appState.recorder.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final suggestions = [
      app.t('पहले साल में क्या सीखूँगा?', 'What will I learn in the first year?'),
      app.t('कितना कमा पाऊँगा?', 'How much can I earn?'),
      app.t('गाँव के पास काम मिलेगा?', 'Can I find work near my village?'),
    ];
    return Padding(
      padding: EdgeInsets.fromLTRB(20, 0, 20, 20 + MediaQuery.viewInsetsOf(context).bottom),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(app.t('5 साल बाद का ${widget.name}', '${widget.name}, 5 years from now'), style: K.display(22)),
          Text(app.t('जवाब सिर्फ़ जाँची हुई जानकारी से', 'Answers only from checked records'), style: K.small),
          const SizedBox(height: 12),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final s in suggestions)
                ActionChip(
                  label: Text(s),
                  onPressed: _busy
                      ? null
                      : () {
                          _q.text = s;
                          _ask(s);
                        },
                ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _q,
                  onSubmitted: (_) => _ask(),
                  decoration: InputDecoration(hintText: app.t('अपना सवाल…', 'Your question…')),
                ),
              ),
              const SizedBox(width: 8),
              MicButton(recording: _recording, busy: _busy, onTap: _mic, size: 52, ring: K.peach),
            ],
          ),
          const SizedBox(height: 14),
          if (_error != null) Text(_error!, style: const TextStyle(color: K.red)),
          if (_answer != null)
            KCard(
              color: _answer!.fallback ? K.amberTint : K.surface,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Icon(_answer!.fallback ? Icons.help_rounded : Icons.auto_awesome_rounded, color: K.peachInk, size: 18),
                      const SizedBox(width: 6),
                      Text(
                        _answer!.fallback ? app.bi('पक्का नहीं पता', 'Not sure') : app.bi('भविष्य का तुम', 'Future you'),
                        style: const TextStyle(fontWeight: FontWeight.w700),
                      ),
                      const Spacer(),
                      ListenButton(text: () => _answer!.text),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Text(_answer!.text, style: const TextStyle(fontSize: 15, height: 1.4)),
                ],
              ),
            ),
        ],
      ),
    );
  }
}
