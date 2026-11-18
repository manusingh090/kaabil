import 'dart:async';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/state.dart';
import '../../app/theme.dart';
import '../../ui/widgets.dart';
import 'voice_intent.dart';

/// Home: greeting, "ask by speaking", the three main doors, the newest mission.
class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> with AppStateRef {
  bool _listening = false;
  bool _thinking = false;
  String? _heard;
  Mission? _newMission;
  int _newSchemes = 0;

  @override
  void initState() {
    super.initState();
    unawaited(_loadExtras());
  }

  Future<void> _loadExtras() async {
    final api = context.api;
    try {
      final results = await Future.wait([api.missions(), api.myAttempts(), api.checkSchemes(), api.myApplications()]);
      final missions = results[0] as List<Mission>;
      final tried = {for (final a in results[1] as List<Attempt>) a.missionId};
      final check = results[2] as EligibilityCheck;
      final applied = {for (final a in results[3] as List<ApplicationInfo>) a.targetId};
      if (!mounted) return;
      setState(() {
        _newMission = missions.where((m) => !tried.contains(m.id)).firstOrNull;
        _newSchemes = check.results.where((r) => r.result != 'no' && !applied.contains(r.schemeId)).length;
      });
    } on ApiException catch (_) {
      // Extras only; the main doors work without them.
    }
  }

  Future<void> _toggleMic() async {
    final app = context.appRead;
    if (_listening) {
      setState(() {
        _listening = false;
        _thinking = true;
      });
      final audio = await app.recorder.stop();
      if (audio == null) {
        setState(() => _thinking = false);
        return;
      }
      try {
        final text = await app.api.transcribe(audio.bytes, lang: app.lang, filename: audio.filename);
        _handle(text);
      } on ApiException catch (_) {
        if (mounted) await _typeInstead();
      } finally {
        if (mounted) setState(() => _thinking = false);
      }
      return;
    }
    await app.speaker.stop();
    final ok = await app.recorder.start();
    if (!ok) {
      if (mounted) await _typeInstead();
      return;
    }
    setState(() {
      _listening = true;
      _heard = null;
    });
  }

  Future<void> _typeInstead() async {
    final app = context.appRead;
    final ctrl = TextEditingController();
    final text = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(app.bi('लिखकर पूछें', 'Type your question')),
        content: TextField(
          controller: ctrl,
          autofocus: true,
          decoration: InputDecoration(
            hintText: app.t('जैसे: मुझे कौन सी स्कॉलरशिप मिलेगी?', 'e.g. Which scholarship can I get?'),
          ),
          onSubmitted: (v) => Navigator.pop(context, v),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: Text(app.t('रहने दें', 'Cancel'))),
          FilledButton(onPressed: () => Navigator.pop(context, ctrl.text), child: Text(app.t('पूछें', 'Ask'))),
        ],
      ),
    );
    if (text != null && text.trim().isNotEmpty) _handle(text);
  }

  void _handle(String text) {
    final route = routeForRequest(text);
    if (route != null) {
      context.push(route);
      return;
    }
    setState(() => _heard = text);
    context.appRead.say(context.appRead.t('मैंने सुना: $text. नीचे से चुनो।', 'I heard: $text. Pick one below.'));
  }

  @override
  void dispose() {
    if (_listening) appState.recorder.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final name = (app.user?.name ?? '').split(' ').first;
    return SafeArea(
      child: PhoneColumn(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 20, 20, 12),
          children: [
            Row(
              children: [
                Expanded(
                  child: Align(
                    alignment: Alignment.centerLeft,
                    child: FittedBox(
                      child: Text('Kaabil', style: K.display(28, color: K.blue, height: 1)),
                    ),
                  ),
                ),
                Tooltip(
                  message: app.t('भाषा बदलें', 'Change language'),
                  child: OutlinedButton(
                    onPressed: () => app.setLang(app.hindi ? 'en' : 'hi'),
                    style: OutlinedButton.styleFrom(padding: const EdgeInsets.symmetric(horizontal: 12)),
                    child: Text(app.hindi ? 'हिं · EN' : 'EN · हिं', style: const TextStyle(fontSize: 15)),
                  ),
                ),
                const SizedBox(width: 6),
                ListenButton(
                  text: () => app.t(
                    'नमस्ते $name. बोलकर पूछो, या चुनो: मुझे जानो, मेरा रास्ता, पैसा ढूँढो।${_newSchemes > 0 ? ' $_newSchemes योजनाएँ तुम्हारे लिए हैं।' : ''}',
                    'Namaste $name. Ask by speaking, or pick: know me, plan my path, find money.',
                  ),
                ),
                const SizedBox(width: 6),
                RoundButton(
                  icon: Icons.person_rounded,
                  tooltip: app.t('मेरा खाता', 'My account'),
                  onPressed: () => context.push('/settings'),
                ),
              ],
            ),
            const SizedBox(height: 16),
            Text(app.t('नमस्ते, $name', 'Namaste, $name'), style: K.display(30)),
            Text(app.bi('आज क्या करना है?', 'What shall we do today?'), style: K.small.copyWith(fontSize: 15)),
            const SizedBox(height: 16),
            Container(
              padding: const EdgeInsets.fromLTRB(20, 18, 18, 18),
              decoration: BoxDecoration(color: K.blue, borderRadius: BorderRadius.circular(24)),
              child: Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          _listening
                              ? app.t('सुन रहा हूँ…', 'Listening…')
                              : _thinking
                              ? app.t('समझ रहा हूँ…', 'Understanding…')
                              : app.t('बोलकर पूछिए', 'Ask by speaking'),
                          style: K.display(22, color: Colors.white, height: 1.2),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          _listening
                              ? app.t(
                                  'किसी भी भाषा में बोलो। रुकने के लिए फिर दबाओ।',
                                  'Speak in any language. Tap again to stop.',
                                )
                              : _heard != null
                              ? app.t('सुना: "$_heard"', 'Heard: "$_heard"')
                              : app.t(
                                  'माइक दबाकर कुछ भी पूछो: "मुझे कौन सी स्कॉलरशिप मिलेगी?"',
                                  'Tap the mic and ask anything: "मुझे कौन सी स्कॉलरशिप मिलेगी?"',
                                ),
                          style: TextStyle(color: Colors.white.withValues(alpha: .9), fontSize: 14),
                        ),
                        if (_listening) ...[
                          const SizedBox(height: 10),
                          Waveform(bars: 14, width: 4, level: app.recorder.level, maxHeight: 24),
                        ],
                      ],
                    ),
                  ),
                  const SizedBox(width: 16),
                  MicButton(
                    recording: _listening,
                    busy: _thinking,
                    onTap: _toggleMic,
                    size: 76,
                    idle: K.saffron,
                    ring: Colors.white,
                    iconColor: K.ink,
                  ),
                ],
              ),
            ),
            const SizedBox(height: 16),
            _Door(
              icon: Icons.person_rounded,
              tint: K.peach,
              ink: K.peachInk,
              title: app.t('मुझे जानो', 'Know me'),
              subtitle: app.t('Know me · अपनी कहानी बताओ', 'मुझे जानो · tell your story'),
              onTap: () => context.push('/kahani'),
            ),
            const SizedBox(height: 10),
            _Door(
              icon: Icons.map_rounded,
              tint: K.blueTint,
              ink: K.blue,
              title: app.t('मेरा रास्ता', 'Plan my path'),
              subtitle: app.t('Plan my path · Career GPS', 'मेरा रास्ता · Career GPS'),
              onTap: () => context.go('/path'),
            ),
            const SizedBox(height: 10),
            _Door(
              icon: Icons.currency_rupee_rounded,
              tint: K.greenTint,
              ink: K.green,
              title: app.t('पैसा ढूँढो', 'Find money'),
              subtitle: app.t('Find money · scholarships', 'पैसा ढूँढो · scholarships'),
              badge: _newSchemes > 0 ? app.t('$_newSchemes नए', '$_newSchemes new') : null,
              onTap: () => context.go('/money'),
            ),
            const SizedBox(height: 10),
            KCard(
              onTap: () => context.push('/card'),
              child: Row(
                children: [
                  const Icon(Icons.badge_rounded, color: K.blue),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Text(
                      app.bi('मेरा Kaabil Card', 'My Kaabil Card'),
                      style: const TextStyle(fontWeight: FontWeight.w600),
                    ),
                  ),
                  const Icon(Icons.chevron_right_rounded, color: K.muted),
                ],
              ),
            ),
            if (_newMission != null) ...[
              const SizedBox(height: 16),
              KCard(
                color: K.amberTint,
                border: null,
                radius: 16,
                onTap: () => context.push('/missions/${_newMission!.id}'),
                child: Row(
                  children: [
                    const Icon(Icons.work_rounded, color: K.amber, size: 22),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text.rich(
                        TextSpan(
                          children: [
                            TextSpan(
                              text: app.t('नया मिशन: ', 'New mission: '),
                              style: const TextStyle(fontWeight: FontWeight.w700),
                            ),
                            TextSpan(text: _newMission!.title),
                          ],
                        ),
                        style: const TextStyle(fontSize: 14),
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                    const SizedBox(width: 8),
                    Text(
                      formatInr(_newMission!.payInr),
                      style: const TextStyle(fontWeight: FontWeight.w700, color: K.green, fontSize: 15),
                    ),
                  ],
                ),
              ),
            ],
            const SizedBox(height: 18),
            const SavedOnPhone(),
          ],
        ),
      ),
    );
  }
}

class _Door extends StatelessWidget {
  const _Door({
    required this.icon,
    required this.tint,
    required this.ink,
    required this.title,
    required this.subtitle,
    required this.onTap,
    this.badge,
  });

  final IconData icon;
  final Color tint;
  final Color ink;
  final String title;
  final String subtitle;
  final String? badge;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => KCard(
    radius: 20,
    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
    onTap: onTap,
    child: Row(
      children: [
        Container(
          width: 56,
          height: 56,
          decoration: BoxDecoration(color: tint, borderRadius: BorderRadius.circular(16)),
          child: Icon(icon, size: 28, color: ink),
        ),
        const SizedBox(width: 14),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 19)),
              Text(subtitle, style: K.small.copyWith(fontSize: 14)),
            ],
          ),
        ),
        if (badge != null)
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
            decoration: BoxDecoration(color: K.green, borderRadius: BorderRadius.circular(12)),
            child: Text(
              badge!,
              style: const TextStyle(color: Colors.white, fontSize: 13, fontWeight: FontWeight.w700),
            ),
          )
        else
          const Icon(Icons.chevron_right_rounded, color: K.muted),
      ],
    ),
  );
}
