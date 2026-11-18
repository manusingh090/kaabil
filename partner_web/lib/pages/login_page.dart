// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../app/session.dart';
import '../ui/widgets.dart';

/// Demo accounts from `python -m scripts.seed --demo` (synthetic data).
const _demoAccounts = [
  ('Gram Panchayat Velhe', 'Partner', '+919000200001'),
  ('Pune Skills NGO', 'Partner', '+919000200002'),
  ('Bharat Textiles', 'Employer', '+919000200003'),
  ('District Admin', 'Admin', '+919000090001'),
];

class LoginPage extends StatefulWidget {
  const LoginPage({super.key});

  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final _phone = TextEditingController();
  final _code = TextEditingController();
  late final _server = TextEditingController(text: context.session.server);
  bool _codeSent = false;
  bool _busy = false;
  String? _provider;
  String? _error;

  @override
  void dispose() {
    _phone.dispose();
    _code.dispose();
    _server.dispose();
    super.dispose();
  }

  Future<void> _run(Future<void> Function() action) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      if (_server.text.trim() != context.session.server) await context.session.setServer(_server.text);
      await action();
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _sendCode() => _run(() async {
        if (_phone.text.trim().length < 10) throw ApiException(400, 'invalid_phone', 'Enter a 10-digit mobile number');
        _provider = await context.api.sendOtp(_phone.text.trim());
        setState(() => _codeSent = true);
      });

  Future<void> _verify() => _run(() async {
        final session = context.session;
        final result = await session.api.verifyOtp(_phone.text.trim(), _code.text.trim(), create: false);
        if (!portalRoles.contains(result.user.role)) {
          throw ApiException(403, 'wrong_portal',
              'This portal is for panchayats, NGOs, employers and district admins. Students and teachers use the Kaabil app.');
        }
        await session.signIn(result);
      });

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final text = Theme.of(context).textTheme;
    final wide = MediaQuery.sizeOf(context).width >= 980;

    final form = ConstrainedBox(
      constraints: const BoxConstraints(maxWidth: 440),
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(28),
          child: AutofillGroup(
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Text('Sign in', style: text.headlineSmall?.copyWith(fontWeight: FontWeight.w700)),
              const SizedBox(height: 6),
              Text('Use the mobile number your district admin registered. We send a one-time code.',
                  style: TextStyle(color: scheme.onSurfaceVariant)),
              const SizedBox(height: 24),
              TextField(
                controller: _phone,
                enabled: !_codeSent && !_busy,
                keyboardType: TextInputType.phone,
                autofillHints: const [AutofillHints.telephoneNumber],
                decoration: const InputDecoration(labelText: 'Mobile number', prefixText: '+91  ', prefixIcon: Icon(Icons.phone_outlined)),
                onSubmitted: (_) => _sendCode(),
              ),
              if (_codeSent) ...[
                const SizedBox(height: 16),
                TextField(
                  controller: _code,
                  autofocus: true,
                  enabled: !_busy,
                  keyboardType: TextInputType.number,
                  autofillHints: const [AutofillHints.oneTimeCode],
                  decoration: InputDecoration(
                    labelText: 'One-time code',
                    prefixIcon: const Icon(Icons.password),
                    helperText: _provider == 'dev' ? 'Demo server: the code is 123456' : 'Check the SMS on your phone',
                  ),
                  onSubmitted: (_) => _verify(),
                ),
              ],
              if (_error != null) ...[const SizedBox(height: 16), ErrorPanel(message: _error!)],
              const SizedBox(height: 20),
              FilledButton(
                onPressed: _busy ? null : (_codeSent ? _verify : _sendCode),
                child: _busy
                    ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                    : Text(_codeSent ? 'Sign in' : 'Send code'),
              ),
              if (_codeSent)
                TextButton(
                  onPressed: _busy ? null : () => setState(() {
                    _codeSent = false;
                    _code.clear();
                  }),
                  child: const Text('Use a different number'),
                ),
              const SizedBox(height: 8),
              const Divider(),
              ExpansionTile(
                tilePadding: EdgeInsets.zero,
                title: const Text('Demo accounts', style: TextStyle(fontSize: 14)),
                subtitle: const Text('Synthetic data from the seed script', style: TextStyle(fontSize: 12)),
                children: [
                  for (final (name, role, phone) in _demoAccounts)
                    ListTile(
                      dense: true,
                      contentPadding: EdgeInsets.zero,
                      leading: const Icon(Icons.person_outline),
                      title: Text(name),
                      subtitle: Text('$role · $phone'),
                      onTap: _codeSent ? null : () => setState(() => _phone.text = phone.substring(3)),
                    ),
                ],
              ),
              ExpansionTile(
                tilePadding: EdgeInsets.zero,
                title: const Text('Server', style: TextStyle(fontSize: 14)),
                subtitle: Text(context.session.server, style: const TextStyle(fontSize: 12)),
                children: [
                  TextField(controller: _server, decoration: const InputDecoration(labelText: 'Kaabil server address', isDense: true)),
                  const SizedBox(height: 8),
                ],
              ),
            ]),
          ),
        ),
      ),
    );

    final hero = Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
      Container(
        width: 56,
        height: 56,
        decoration: BoxDecoration(color: scheme.primary, borderRadius: BorderRadius.circular(16)),
        alignment: Alignment.center,
        child: Text('क', style: TextStyle(color: scheme.onPrimary, fontSize: 30, fontWeight: FontWeight.w700)),
      ),
      const SizedBox(height: 20),
      Text('Kaabil Partner Portal', style: text.displaySmall?.copyWith(fontWeight: FontWeight.w800, color: scheme.primary)),
      const SizedBox(height: 12),
      Text('Open real opportunities for rural students.', style: text.titleLarge),
      const SizedBox(height: 24),
      for (final (icon, line) in const [
        (Icons.assignment_outlined, 'Post paid Gaon Missions that students complete offline'),
        (Icons.work_outline, 'Share apprenticeships, internships and jobs'),
        (Icons.fact_check_outlined, 'Check scheme eligibility with clear reasons'),
        (Icons.verified_outlined, 'Verify a student\'s Proof of Skill in one tap'),
      ])
        Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: Row(children: [Icon(icon, color: scheme.primary), const SizedBox(width: 12), Flexible(child: Text(line))]),
        ),
      const SizedBox(height: 8),
      OutlinedButton.icon(
        onPressed: () => context.go('/check'),
        icon: const Icon(Icons.qr_code_scanner),
        label: const Text('Verify a credential without signing in'),
      ),
    ]);

    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: wide
                ? ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 1040),
                    child: Row(crossAxisAlignment: CrossAxisAlignment.center, children: [
                      Expanded(child: hero),
                      const SizedBox(width: 48),
                      form,
                    ]),
                  )
                : Column(children: [hero, const SizedBox(height: 32), form]),
          ),
        ),
      ),
    );
  }
}
