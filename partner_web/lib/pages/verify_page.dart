import 'dart:convert';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../app/session.dart';
import '../app/theme.dart';
import '../ui/widgets.dart';

final _uuid = RegExp(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}');

/// What the employer pasted: a QR link / credential id, or the full signed credential JSON.
class _Presented {
  _Presented.id(this.id) : vc = null, signature = null;
  _Presented.full(this.vc, this.signature) : id = null;

  final String? id;
  final Json? vc;
  final String? signature;

  static _Presented? parse(String input) {
    final text = input.trim();
    if (text.startsWith('{')) {
      final data = jsonDecode(text) as Json;
      final vc = (data['vc'] ?? data) as Json;
      final sig = data['signature'] as String?;
      if (sig == null) throw const FormatException('The JSON has no "signature" field');
      return _Presented.full(vc, sig);
    }
    final match = _uuid.allMatches(text).lastOrNull;
    return match == null ? null : _Presented.id(match.group(0));
  }
}

/// Inside the portal shell.
class VerifyPage extends StatelessWidget {
  const VerifyPage({super.key, this.initial});

  final String? initial;

  @override
  Widget build(BuildContext context) => PageBody(
        title: 'Verify a Proof of Skill',
        subtitle: 'Students show a QR code on their phone. Paste the link or the credential to check that Kaabil issued it '
            'and that nothing was changed.',
        children: [_VerifyPanel(initial: initial)],
      );
}

/// Public (no sign-in) version, linked from the login page.
class PublicVerifyPage extends StatelessWidget {
  const PublicVerifyPage({super.key, this.initial});

  final String? initial;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(
          title: const Text('Kaabil · Verify a Proof of Skill'),
          actions: [TextButton(onPressed: () => context.go('/login'), child: const Text('Partner sign in'))],
        ),
        body: PageBody(
          title: 'Is this credential real?',
          subtitle: 'Paste the link from the student\'s QR code, or the credential they shared.',
          children: [_VerifyPanel(initial: initial)],
        ),
      );
}

class _VerifyPanel extends StatefulWidget {
  const _VerifyPanel({this.initial});

  final String? initial;

  @override
  State<_VerifyPanel> createState() => _VerifyPanelState();
}

class _VerifyPanelState extends State<_VerifyPanel> {
  late final _input = TextEditingController(text: widget.initial ?? '');
  VerifyResult? _result;
  _Presented? _presented;
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    if ((widget.initial ?? '').isNotEmpty) WidgetsBinding.instance.addPostFrameCallback((_) => _verify());
  }

  @override
  void dispose() {
    _input.dispose();
    super.dispose();
  }

  Future<void> _verify() async {
    setState(() {
      _busy = true;
      _error = null;
      _result = null;
    });
    try {
      final presented = _Presented.parse(_input.text);
      if (presented == null) throw const FormatException('Paste a Kaabil verify link, a credential ID, or the credential JSON');
      final api = context.api;
      final result = presented.id != null
          ? await api.verifyCredentialById(presented.id!)
          : await api.verifyCredential(presented.vc!, presented.signature!);
      setState(() {
        _presented = presented;
        _result = result;
      });
    } on FormatException catch (e) {
      setState(() => _error = e.message);
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      SectionCard(
        title: 'Credential',
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          TextField(
            controller: _input,
            minLines: 3,
            maxLines: 10,
            style: const TextStyle(fontFamily: 'monospace', fontSize: 13),
            decoration: const InputDecoration(
              hintText: 'https://…/credentials/verify/3f2c…   or   {"vc": {...}, "signature": "..."}',
              alignLabelWithHint: true,
            ),
          ),
          const SizedBox(height: 16),
          Row(children: [
            FilledButton.icon(
              onPressed: _busy ? null : _verify,
              icon: _busy ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.verified),
              label: const Text('Verify'),
            ),
            const SizedBox(width: 12),
            TextButton(onPressed: () => setState(() {
              _input.clear();
              _result = null;
              _error = null;
            }), child: const Text('Clear')),
          ]),
        ]),
      ),
      const SizedBox(height: 20),
      if (_error != null) ErrorPanel(message: _error!),
      if (_result != null) _ResultCard(result: _result!, presented: _presented),
      const SizedBox(height: 20),
      const InfoBanner('Kaabil signs every credential with an Ed25519 key when a teacher approves the student\'s work. '
          'If even one character of the credential is changed, the signature check fails.', icon: Icons.lock_outline),
    ]);
  }
}

class _ResultCard extends StatelessWidget {
  const _ResultCard({required this.result, required this.presented});

  final VerifyResult result;
  final _Presented? presented;

  @override
  Widget build(BuildContext context) {
    final valid = result.valid;
    final color = valid ? StatusColors.good : StatusColors.bad;
    final vc = presented?.vc;
    final subject = vc?['credentialSubject'] as Json?;
    final skill = subject?['skill'] as Json?;
    final evidence = vc?['evidence'] as Json?;
    return Card(
      color: color.withValues(alpha: 0.08),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16), side: BorderSide(color: color, width: 2)),
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Icon(valid ? Icons.verified : Icons.gpp_bad, color: color, size: 40),
            const SizedBox(width: 14),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(valid ? 'Valid credential' : 'Not valid',
                    style: Theme.of(context).textTheme.headlineSmall?.copyWith(color: color, fontWeight: FontWeight.w800)),
                Text(valid ? 'Issued by Kaabil and unchanged.' : 'Do not trust this credential: ${result.reason}.'),
              ]),
            ),
          ]),
          const SizedBox(height: 20),
          Wrap(spacing: 24, runSpacing: 16, children: [
            if (subject?['name'] != null) InfoTile(icon: Icons.person_outline, label: 'Student', value: '${subject!['name']}'),
            if (skill?['name'] != null) InfoTile(icon: Icons.workspace_premium_outlined, label: 'Skill', value: humanize('${skill!['name']}')),
            if (vc?['validFrom'] != null)
              InfoTile(icon: Icons.event_outlined, label: 'Issued', value: formatDate(DateTime.tryParse('${vc!['validFrom']}'))),
            if (evidence?['mission_title'] != null)
              InfoTile(icon: Icons.assignment_turned_in_outlined, label: 'Evidence', value: '${evidence!['mission_title']}'),
            if (evidence?['approved_by'] != null) InfoTile(icon: Icons.school_outlined, label: 'Approved by', value: '${evidence!['approved_by']}'),
            if (result.credentialId != null) InfoTile(icon: Icons.tag, label: 'Credential ID', value: result.credentialId!.substring(0, 8)),
            InfoTile(icon: Icons.account_balance_outlined, label: 'Issuer', value: result.issuer),
          ]),
        ]),
      ),
    );
  }
}
