// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';

import '../../app/theme.dart';
import '../app.dart';
import 'card_screen.dart';
import 'know_me_screen.dart';
import 'profile_screen.dart';

/// "Know me" when there is no profile yet; otherwise the profile and the Kaabil Card.
class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  void _open(BuildContext context, Widget screen) =>
      Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => screen));

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final profile = app.profile;
    final name = app.me?.name ?? '';
    return Scaffold(
      appBar: AppBar(
        title: const Text('Kaabil'),
        actions: [
          IconButton(
            key: const Key('sign-out'),
            tooltip: app.l('Sign out', 'लॉग आउट', 'लॉग आउट'),
            icon: const Icon(Icons.logout),
            onPressed: app.signOut,
          ),
        ],
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Text(
              name.isEmpty ? app.l('Namaste!', 'नमस्ते!', 'नमस्कार!') : '${app.l('Namaste', 'नमस्ते', 'नमस्कार')}, $name',
              style: K.display(28),
            ),
            const SizedBox(height: 8),
            Text(
              profile == null
                  ? app.l('Tell Kaabil about your day. It takes 3 to 4 minutes.',
                      'काबिल को अपने दिन के बारे में बताइए। 3 से 4 मिनट लगेंगे।',
                      'काबिलला तुमच्या दिवसाबद्दल सांगा. 3 ते 4 मिनिटे लागतील.')
                  : app.l('Your profile is saved.', 'आपकी प्रोफ़ाइल सेव है।', 'तुमची प्रोफाइल सेव्ह आहे.'),
              style: const TextStyle(color: K.muted, fontSize: 16),
            ),
            const SizedBox(height: 24),
            if (profile == null)
              _BigButton(
                key: const Key('know-me'),
                icon: Icons.mic,
                label: app.l('Know me', 'मुझे जानो', 'मला ओळखा'),
                onTap: () => _open(context, const KnowMeScreen()),
              )
            else ...[
              _BigButton(
                key: const Key('my-card'),
                icon: Icons.badge_outlined,
                label: app.l('My Kaabil Card', 'मेरा काबिल कार्ड', 'माझे काबिल कार्ड'),
                onTap: () => _open(context, CardScreen(card: profile.card!)),
              ),
              const SizedBox(height: 12),
              _BigButton(
                key: const Key('my-profile'),
                icon: Icons.person_outline,
                label: app.l('My profile', 'मेरी प्रोफ़ाइल', 'माझी प्रोफाइल'),
                onTap: () => _open(context, const ProfileScreen()),
              ),
              const SizedBox(height: 12),
              TextButton.icon(
                key: const Key('redo'),
                icon: const Icon(Icons.refresh),
                label: Text(app.l('Do "Know me" again', '"मुझे जानो" फिर से करें', '"मला ओळखा" पुन्हा करा')),
                onPressed: () => _open(context, const KnowMeScreen()),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _BigButton extends StatelessWidget {
  const _BigButton({super.key, required this.icon, required this.label, required this.onTap});

  final IconData icon;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => FilledButton.icon(
        style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(72)),
        icon: Icon(icon, size: 30),
        label: Text(label, style: const TextStyle(fontSize: 20)),
        onPressed: onTap,
      );
}
