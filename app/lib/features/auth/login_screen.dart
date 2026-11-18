// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/state.dart';
import '../../app/theme.dart';
import '../../ui/widgets.dart';

/// Phone number and one-time code. A new phone makes a student (or teacher) account; partners use the portal.
class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _phone = TextEditingController();
  final _code = TextEditingController();
  bool _codeSent = false;
  bool _busy = false;
  bool _teacher = false;
  String? _provider;
  String? _error;

  String get _e164 {
    final digits = _phone.text.replaceAll(RegExp(r'\D'), '');
    return digits.length == 12 && digits.startsWith('91') ? '+$digits' : '+91$digits';
  }

  Future<void> _send() async {
    final digits = _phone.text.replaceAll(RegExp(r'\D'), '');
    if (digits.length != 10 && !(digits.length == 12 && digits.startsWith('91'))) {
      setState(() => _error = context.appRead.t('10 अंकों का मोबाइल नंबर लिखें', 'Enter a 10-digit mobile number'));
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final provider = await context.api.sendOtp(_e164);
      setState(() {
        _codeSent = true;
        _provider = provider;
      });
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _verify() async {
    final app = context.appRead;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await app.signIn(_e164, _code.text.trim(), signup: {'role': _teacher ? 'teacher' : 'student', 'lang': app.lang});
    } on ApiException catch (e) {
      setState(() => _error = e.code == 'invalid_code' ? app.t('कोड गलत है', 'That code is wrong') : e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _editServer() async {
    final app = context.appRead;
    final ctrl = TextEditingController(text: app.server);
    final url = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Server'),
        content: TextField(
          controller: ctrl,
          decoration: const InputDecoration(hintText: 'http://192.168.1.5:8000'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(context, ctrl.text), child: const Text('Save')),
        ],
      ),
    );
    if (url != null && url.trim().isNotEmpty) await app.setServer(url);
  }

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    return Scaffold(
      body: SafeArea(
        child: PhoneColumn(
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
            children: [
              Row(
                children: [
                  Text('Kaabil', style: K.display(28, color: K.blue, height: 1)),
                  const Spacer(),
                  OutlinedButton(
                    onPressed: () => app.setLang(app.hindi ? 'en' : 'hi'),
                    child: Text(app.hindi ? 'हिंदी · EN' : 'EN · हिंदी'),
                  ),
                ],
              ),
              const SizedBox(height: 28),
              Text(app.t('नमस्ते!', 'Namaste!'), style: K.display(32)),
              Text(app.bi('अपना मोबाइल नंबर डालें', 'Enter your mobile number'), style: K.small.copyWith(fontSize: 15)),
              const SizedBox(height: 20),
              TextField(
                controller: _phone,
                enabled: !_codeSent,
                keyboardType: TextInputType.phone,
                inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9 +]'))],
                style: const TextStyle(fontSize: 20, letterSpacing: 1),
                decoration: const InputDecoration(prefixText: '+91  ', hintText: '98765 43210'),
                onSubmitted: (_) => _send(),
              ),
              if (_codeSent) ...[
                const SizedBox(height: 14),
                TextField(
                  controller: _code,
                  autofocus: true,
                  keyboardType: TextInputType.number,
                  maxLength: 6,
                  style: const TextStyle(fontSize: 22, letterSpacing: 6),
                  decoration: InputDecoration(labelText: app.bi('SMS में आया कोड', 'Code from SMS'), counterText: ''),
                  onSubmitted: (_) => _verify(),
                ),
                if (_provider == 'dev')
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Text(app.t('डेमो सर्वर: कोड 123456 है', 'Demo server: the code is 123456'), style: K.small),
                  ),
              ],
              if (_error != null)
                Padding(
                  padding: const EdgeInsets.only(top: 10),
                  child: Row(
                    children: [
                      const Icon(Icons.error_rounded, color: K.red, size: 18),
                      const SizedBox(width: 6),
                      Expanded(
                        child: Text(_error!, style: const TextStyle(color: K.red)),
                      ),
                    ],
                  ),
                ),
              const SizedBox(height: 18),
              BigButton(
                label: _codeSent ? app.bi('आगे बढ़ें', 'Continue') : app.bi('कोड भेजें', 'Send code'),
                busy: _busy,
                onPressed: _codeSent ? _verify : _send,
              ),
              if (_codeSent)
                TextButton(
                  onPressed: () => setState(() {
                    _codeSent = false;
                    _code.clear();
                  }),
                  child: Text(app.bi('नंबर बदलें', 'Change number')),
                ),
              const SizedBox(height: 20),
              KCard(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                child: SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  value: _teacher,
                  onChanged: (v) => setState(() => _teacher = v),
                  title: Text(app.bi('मैं शिक्षक हूँ', "I'm a teacher"), style: const TextStyle(fontWeight: FontWeight.w600)),
                  subtitle: Text(
                    app.t('नए खाते के लिए। शिक्षक मिशन जाँचते हैं।', 'For new accounts. Teachers check missions.'),
                    style: K.small,
                  ),
                ),
              ),
              const SizedBox(height: 16),
              Row(
                children: [
                  const Icon(Icons.lock_rounded, size: 16, color: K.muted),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      app.t(
                        'नंबर सिर्फ़ लॉग-इन के लिए है। किसी को नहीं दिखेगा।',
                        'Your number is only for signing in. Nobody else sees it.',
                      ),
                      style: K.small,
                    ),
                  ),
                ],
              ),
              Align(
                alignment: Alignment.centerLeft,
                child: TextButton.icon(
                  onPressed: _editServer,
                  icon: const Icon(Icons.dns_rounded, size: 16),
                  label: Text('Server: ${app.server}', style: K.tiny),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
