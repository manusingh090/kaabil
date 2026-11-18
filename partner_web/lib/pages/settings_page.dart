// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../app/session.dart';
import '../app/theme.dart';
import '../ui/widgets.dart';

class SettingsPage extends StatefulWidget {
  const SettingsPage({super.key});

  @override
  State<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<SettingsPage> {
  late final _server = TextEditingController(text: context.session.server);
  bool? _reachable;

  @override
  void dispose() {
    _server.dispose();
    super.dispose();
  }

  Future<void> _test() async {
    final api = KaabilApi(baseUrl: _server.text.trim());
    try {
      final ok = await api.health();
      setState(() => _reachable = ok);
    } on ApiException {
      setState(() => _reachable = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final session = context.session;
    final user = session.user!;
    return PageBody(
      title: 'Settings',
      children: [
        ResponsiveGrid(minWidth: 460, children: [
          SectionCard(
            title: 'Your account',
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Wrap(spacing: 24, runSpacing: 16, children: [
                InfoTile(icon: Icons.person_outline, label: 'Name', value: user.name),
                InfoTile(icon: Icons.badge_outlined, label: 'Account type', value: user.kindLabel),
                InfoTile(icon: Icons.place_outlined, label: 'District', value: user.district ?? '—'),
              ]),
              const SizedBox(height: 16),
              Text('What your account can do', style: Theme.of(context).textTheme.labelLarge),
              const SizedBox(height: 8),
              Wrap(spacing: 6, runSpacing: 6, children: [
                for (final c in (user.capabilities.toList()..sort()))
                  Chip(label: Text(humanize(c)), visualDensity: VisualDensity.compact),
              ]),
              const SizedBox(height: 20),
              OutlinedButton.icon(onPressed: session.signOut, icon: const Icon(Icons.logout), label: const Text('Sign out')),
            ]),
          ),
          SectionCard(
            title: 'Server',
            subtitle: 'The Kaabil API this portal talks to (same server as the student app).',
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              TextField(controller: _server, decoration: const InputDecoration(labelText: 'Server address')),
              const SizedBox(height: 12),
              Wrap(spacing: 12, runSpacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: [
                OutlinedButton(onPressed: _test, child: const Text('Test connection')),
                FilledButton(
                  onPressed: () async {
                    await session.setServer(_server.text);
                    if (context.mounted) showSnack(context, 'Server saved.');
                  },
                  child: const Text('Save'),
                ),
                if (_reachable != null)
                  StatusChip(_reachable! ? 'Connected' : 'Not reachable',
                      color: _reachable! ? StatusColors.good : StatusColors.bad, icon: _reachable! ? Icons.check : Icons.close),
              ]),
            ]),
          ),
        ]),
        const SizedBox(height: 16),
        const SectionCard(
          title: 'About Kaabil',
          child: Text('Kaabil helps rural students discover their skills, find scholarships, prove skills through paid local '
              'missions, and connect with mentors and openings. Built by Team Cache Me (AIT Pune) for the Citi India '
              'Hackathon. Open source, Apache 2.0.'),
        ),
      ],
    );
  }
}
