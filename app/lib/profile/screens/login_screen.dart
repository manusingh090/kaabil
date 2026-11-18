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
      setState(() => _error = app.l('Enter a 10-digit mobile number.', '10 अंकों का मोबाइल नंबर लिखें।',
          '10 अंकी मोबाइल नंबर लिहा.'));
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
                Text('Kaabil', style: K.display(40, color: K.blue)),
                const SizedBox(height: 8),
                Text(app.l('Choose your language', 'अपनी भाषा चुनें', 'तुमची भाषा निवडा'),
                    style: const TextStyle(color: K.muted)),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  children: [
                    for (final entry in languages.entries)
                      ChoiceChip(
                        key: Key('lang-${entry.key}'),
                        label: Text(entry.value),
                        selected: app.lang == entry.key,
                        onSelected: (_) => app.setLang(entry.key),
                      ),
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
                  Text(_error!, key: const Key('login-error'), style: const TextStyle(color: K.red)),
                ],
                const SizedBox(height: 24),
                FilledButton(
                  key: const Key('login'),
                  onPressed: _busy ? null : _login,
                  child: Text(_busy ? '...' : app.l('Continue', 'आगे बढ़ें', 'पुढे जा')),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
