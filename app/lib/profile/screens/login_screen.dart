// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/theme.dart';
import '../app.dart';
import '../state.dart';

/// Pick a language, enter a phone number and the prototype code (1234).
class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _phone = TextEditingController();
  final _code = TextEditingController(text: '1234');
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _phone.dispose();
    _code.dispose();
    super.dispose();
  }

  Future<void> _login() async {
    final app = context.profileState;
    final digits = _phone.text.replaceAll(RegExp(r'\D'), '');
    if (!RegExp(r'^[6-9]\d{9}$').hasMatch(digits)) {
      setState(
        () => _error = app.l(
          'Enter a 10-digit mobile number.',
          '10 अंकों का मोबाइल नंबर लिखें।',
          '10 अंकी मोबाइल नंबर लिहा.',
        ),
      );
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await app.login('+91$digits');
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// Fill the number of a demo account and log in with the prototype code.
  Future<void> _demo(String phone) async {
    _phone.text = phone;
    _code.text = '1234';
    await _login();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 420),
            child: ListView(
              padding: const EdgeInsets.all(24),
              shrinkWrap: true,
              children: [
                Center(
                  child: Container(
                    width: 84,
                    height: 84,
                    alignment: Alignment.center,
                    decoration: BoxDecoration(
                      color: K.saffron,
                      shape: BoxShape.circle,
                      border: Border.all(color: K.peach, width: 6),
                    ),
                    child: Text('K', style: K.display(40, height: 1)),
                  ),
                ),
                const SizedBox(height: 12),
                Center(
                  child: Text('Kaabil', style: K.display(40, color: K.blue, height: 1)),
                ),
                Center(
                  child: Text(
                    app.l('Your skills, your path', 'आपका हुनर, आपका रास्ता', 'तुमचे कौशल्य, तुमचा मार्ग'),
                    style: const TextStyle(fontSize: 15, color: K.muted),
                  ),
                ),
                const SizedBox(height: 28),
                Text(
                  app.l('Choose your language', 'अपनी भाषा चुनें', 'तुमची भाषा निवडा'),
                  style: const TextStyle(color: K.muted),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    for (final (i, entry) in languages.entries.indexed) ...[
                      if (i > 0) const SizedBox(width: 8),
                      Expanded(
                        child: _LangButton(code: entry.key, label: entry.value, app: app),
                      ),
                    ],
                  ],
                ),
                const SizedBox(height: 24),
                TextField(
                  key: const Key('phone'),
                  controller: _phone,
                  keyboardType: TextInputType.phone,
                  decoration: InputDecoration(
                    prefixText: '+91 ',
                    labelText: app.l('Mobile number', 'मोबाइल नंबर', 'मोबाइल नंबर'),
                  ),
                ),
                const SizedBox(height: 12),
                TextField(
                  key: const Key('code'),
                  controller: _code,
                  keyboardType: TextInputType.number,
                  decoration: InputDecoration(
                    labelText: app.l('Code', 'कोड', 'कोड'),
                    helperText: app.l('Prototype: the code is 1234', 'अभी कोड 1234 है', 'सध्या कोड 1234 आहे'),
                  ),
                ),
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Text(
                    _error!,
                    key: const Key('login-error'),
                    style: const TextStyle(color: K.red),
                  ),
                ],
                const SizedBox(height: 24),
                FilledButton(
                  key: const Key('login'),
                  onPressed: _busy ? null : _login,
                  child: Text(_busy ? '...' : app.l('Continue', 'आगे बढ़ें', 'पुढे जा')),
                ),
                const SizedBox(height: 32),
                Text(
                  app.l('Demo logins (tap to log in)', 'डेमो लॉगिन (छूकर अंदर जाएँ)', 'डेमो लॉगिन (स्पर्श करून आत जा)'),
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 4),
                Text(
                  app.l(
                    'Ready-made accounts from scripts.seed_demo.',
                    'scripts.seed_demo से बने तैयार खाते।',
                    'scripts.seed_demo मधून बनलेली तयार खाती.',
                  ),
                  style: K.small,
                ),
                const SizedBox(height: 10),
                for (final d in _demos) ...[
                  _DemoButton(demo: d, busy: _busy, onTap: () => _demo(d.phone)),
                  const SizedBox(height: 8),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// The demo accounts made by server/scripts/seed_demo.py: student, mentor and employer.
typedef _Demo = ({String phone, IconData icon, String en, String hi, String mr, String who});

const List<_Demo> _demos = [
  (
    phone: '9000000001',
    icon: Icons.school,
    en: 'Student',
    hi: 'विद्यार्थी',
    mr: 'विद्यार्थी',
    who: 'Priya Jadhav · card, plan, group, missions, a module',
  ),
  (
    phone: '9000000010',
    icon: Icons.workspace_premium,
    en: 'Student (full demo)',
    hi: 'विद्यार्थी (पूरा डेमो)',
    mr: 'विद्यार्थी (पूर्ण डेमो)',
    who: 'Sneha Patil · 5 paths with charts, scholarships, 2 proofs, jobs',
  ),
  (
    phone: '9800020004',
    icon: Icons.support_agent,
    en: 'Mentor',
    hi: 'मेंटर',
    mr: 'मार्गदर्शक',
    who: "Meena Jadhav · Priya's group, missions to sign, jobs, modules",
  ),
  (
    phone: '9000300001',
    icon: Icons.storefront,
    en: 'Employer',
    hi: 'काम देने वाले',
    mr: 'काम देणारे',
    who: 'Gupta Kirana, Limb · 2 jobs, Priya accepted for one',
  ),
];

/// One demo account: role, who it is, and the number; tapping logs in.
class _DemoButton extends StatelessWidget {
  const _DemoButton({required this.demo, required this.busy, required this.onTap});

  final _Demo demo;
  final bool busy;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Material(
      color: K.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: const BorderSide(color: K.lineStrong),
      ),
      child: InkWell(
        key: Key('demo-${demo.phone}'),
        borderRadius: BorderRadius.circular(16),
        onTap: busy ? null : onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          child: Row(
            children: [
              Icon(demo.icon, color: K.blue),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      app.l(demo.en, demo.hi, demo.mr),
                      style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                    ),
                    Text(demo.who, style: K.small, maxLines: 1, overflow: TextOverflow.ellipsis),
                  ],
                ),
              ),
              Text(demo.phone, style: K.small),
            ],
          ),
        ),
      ),
    );
  }
}

/// One big language choice; the chosen one is filled blue.
class _LangButton extends StatelessWidget {
  const _LangButton({required this.code, required this.label, required this.app});

  final String code;
  final String label;
  final ProfileState app;

  @override
  Widget build(BuildContext context) {
    final selected = app.lang == code;
    return Material(
      color: selected ? K.blue : K.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: selected ? K.blue : K.lineStrong),
      ),
      child: InkWell(
        key: Key('lang-$code'),
        borderRadius: BorderRadius.circular(16),
        onTap: () => app.setLang(code),
        child: SizedBox(
          height: 56,
          child: Center(
            child: Text(
              label,
              style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700, color: selected ? K.surface : K.ink),
            ),
          ),
        ),
      ),
    );
  }
}
