// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';

import '../../app/theme.dart';
import '../app.dart';
import '../state.dart';
import '../ui.dart';
import 'card_screen.dart';
import 'career_screens.dart';
import 'money_screens.dart';
import 'know_me_screen.dart';
import 'profile_screen.dart';

/// Home: greeting, a big blue card with the main action, and the three student tiles.
/// Before the profile exists the main action is "Know me"; after, it is the Kaabil Card.
/// "Plan my path" and "Find money" are shown as coming soon until their agents exist.
class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  void _open(BuildContext context, Widget screen) =>
      Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => screen));

  /// Know me comes first; a saved plan opens straight away; otherwise the Plan my path chat starts.
  void _planMyPath(BuildContext context) {
    final app = context.profileState;
    if (_needsKnowMe(context)) return;
    _open(context, app.careerPlan != null ? const CareerResultsScreen() : const KnowMeScreen(workflow: 'career'));
  }

  /// Find money: a saved check opens straight away; otherwise the chat starts.
  void _findMoney(BuildContext context) {
    final app = context.profileState;
    if (_needsKnowMe(context)) return;
    _open(context, app.eligibility != null ? const MoneyResultsScreen() : const KnowMeScreen(workflow: 'eligibility'));
  }

  /// Plan my path and Find money build on the profile: Know me comes first.
  bool _needsKnowMe(BuildContext context) {
    final app = context.profileState;
    if (app.profile == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          key: const Key('know-me-first'),
          content: Text(
            app.l(
              'First tell Kaabil about yourself in "Know me".',
              'पहले "मुझे जानो" में काबिल को अपने बारे में बताइए।',
              'आधी "मला ओळखा" मध्ये काबिलला स्वतःबद्दल सांगा.',
            ),
          ),
        ),
      );
      return true;
    }
    return false;
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final profile = app.profile;
    final name = app.me?.name ?? '';
    final hello = app.l('Namaste', 'नमस्ते', 'नमस्कार');
    String? en(String text) => app.lang == 'en' ? null : text;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text('Kaabil', style: K.display(28, color: K.blue, height: 1)),
                    ),
                    _LanguageButton(app: app),
                    const SizedBox(width: 8),
                    RoundButton(
                      key: const Key('sign-out'),
                      icon: Icons.logout,
                      tooltip: app.l('Sign out', 'लॉग आउट', 'लॉग आउट'),
                      onPressed: app.signOut,
                    ),
                  ],
                ),
                const SizedBox(height: 16),
                Text(name.isEmpty ? '$hello!' : '$hello, $name', style: K.display(30)),
                Text(
                  app.l('What shall we do today?', 'आज क्या करना है?', 'आज काय करायचे?') +
                      (app.lang == 'en' ? '' : ' · What shall we do today?'),
                  style: const TextStyle(fontSize: 15, color: K.muted),
                ),
                const SizedBox(height: 16),
                if (profile == null)
                  _Hero(
                    key: const Key('hero-know-me'),
                    title: app.l('Tell us about your day', 'अपने दिन के बारे में बताइए', 'तुमच्या दिवसाबद्दल सांगा'),
                    body: app.l(
                      'Speak or type. Up to 5 questions, 3 to 4 minutes.',
                      'बोलिए या लिखिए। 5 सवाल तक, 3 से 4 मिनट।',
                      'बोला किंवा लिहा. 5 प्रश्नांपर्यंत, 3 ते 4 मिनिटे.',
                    ),
                    icon: Icons.mic,
                    label: app.l('Start', 'शुरू करें', 'सुरू करा'),
                    onTap: () => _open(context, const KnowMeScreen()),
                  )
                else
                  _Hero(
                    key: const Key('my-card'),
                    title: app.l(
                      'Your Kaabil Card is ready',
                      'आपका काबिल कार्ड तैयार है',
                      'तुमचे काबिल कार्ड तयार आहे',
                    ),
                    body: profile.verified
                        ? app.l(
                            'Your teacher has checked it.',
                            'आपके टीचर ने इसे जाँच लिया है।',
                            'तुमच्या शिक्षकांनी ते तपासले आहे.',
                          )
                        : app.l(
                            'You can share it now. It shows "verified" once your teacher checks it.',
                            'आप इसे अभी भेज सकते हैं। टीचर के जाँचने पर इस पर "जाँचा गया" दिखेगा।',
                            'तुम्ही ते आत्ताच पाठवू शकता. शिक्षकांनी तपासल्यावर त्यावर "तपासले" दिसेल.',
                          ),
                    icon: Icons.badge_outlined,
                    label: app.l('Open', 'खोलें', 'उघडा'),
                    badge: StatusBadge(verified: profile.verified),
                    onTap: () => _open(context, CardScreen(card: profile.card!)),
                  ),
                const SizedBox(height: 16),
                if (profile == null)
                  HomeTile(
                    key: const Key('know-me'),
                    icon: Icons.person_outline,
                    tint: K.peach,
                    ink: K.peachInk,
                    title: app.l('Know me', 'मुझे जानो', 'मला ओळखा'),
                    subtitle: en('Know me · tell your story'),
                    onTap: () => _open(context, const KnowMeScreen()),
                  )
                else
                  HomeTile(
                    key: const Key('my-profile'),
                    icon: Icons.person_outline,
                    tint: K.peach,
                    ink: K.peachInk,
                    title: app.l('My profile', 'मेरी प्रोफ़ाइल', 'माझी प्रोफाइल'),
                    subtitle: app.lang == 'en' ? 'See, change or delete' : 'My profile · see, change or delete',
                    onTap: () => _open(context, const ProfileScreen()),
                  ),
                const SizedBox(height: 10),
                HomeTile(
                  key: const Key('plan-path'),
                  icon: Icons.map_outlined,
                  tint: K.blueTint,
                  ink: K.blue,
                  title: app.l('Plan my path', 'मेरा रास्ता', 'माझा मार्ग'),
                  subtitle: app.careerPlan != null
                      ? app.l('Your paths are ready', 'आपके रास्ते तैयार हैं', 'तुमचे मार्ग तयार आहेत') +
                            (app.lang == 'en' ? '' : ' · Your paths')
                      : en('Plan my path · careers'),
                  onTap: () => _planMyPath(context),
                ),
                const SizedBox(height: 10),
                HomeTile(
                  key: const Key('find-money'),
                  icon: Icons.currency_rupee,
                  tint: K.greenTint,
                  ink: K.green,
                  title: app.l('Find money', 'पैसा ढूँढो', 'पैसे शोधा'),
                  subtitle: app.eligibility != null
                      ? app.l(
                              'Your scholarships are checked',
                              'आपकी छात्रवृत्तियाँ जाँची गईं',
                              'तुमच्या शिष्यवृत्ती तपासल्या',
                            ) +
                            (app.lang == 'en' ? '' : ' · Your scholarships')
                      : en('Find money · scholarships'),
                  onTap: () => _findMoney(context),
                ),
                if (profile != null) ...[
                  const SizedBox(height: 16),
                  Center(
                    child: TextButton.icon(
                      key: const Key('redo'),
                      icon: const Icon(Icons.refresh),
                      label: Text(app.l('Do "Know me" again', '"मुझे जानो" फिर से करें', '"मला ओळखा" पुन्हा करा')),
                      onPressed: () => _open(context, const KnowMeScreen()),
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Switches between the three languages, showing the current one.
class _LanguageButton extends StatelessWidget {
  const _LanguageButton({required this.app});

  final ProfileState app;

  @override
  Widget build(BuildContext context) {
    final codes = languages.keys.toList();
    final next = codes[(codes.indexOf(app.lang) + 1) % codes.length];
    return Tooltip(
      message: '${languages[next]}',
      child: OutlinedButton.icon(
        key: const Key('language'),
        onPressed: () => app.setLang(next),
        style: OutlinedButton.styleFrom(
          minimumSize: const Size(44, 44),
          padding: const EdgeInsets.symmetric(horizontal: 14),
        ),
        icon: const Icon(Icons.translate, size: 18, color: K.blue),
        label: Text(languages[app.lang]!, style: const TextStyle(fontSize: 14)),
      ),
    );
  }
}

/// The big blue card at the top of Home: one main action with a round saffron button.
class _Hero extends StatelessWidget {
  const _Hero({
    super.key,
    required this.title,
    required this.body,
    required this.icon,
    required this.label,
    required this.onTap,
    this.badge,
  });

  final String title;
  final String body;
  final IconData icon;
  final String label;
  final VoidCallback onTap;
  final Widget? badge;

  @override
  Widget build(BuildContext context) => Material(
    color: K.blue,
    borderRadius: BorderRadius.circular(24),
    clipBehavior: Clip.antiAlias,
    child: InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 18, 18, 18),
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, style: K.display(22, color: K.surface, height: 1.2)),
                  const SizedBox(height: 4),
                  Text(body, style: const TextStyle(fontSize: 14, color: K.nightLine)),
                  if (badge != null) ...[const SizedBox(height: 10), badge!],
                ],
              ),
            ),
            const SizedBox(width: 16),
            Semantics(
              button: true,
              label: label,
              child: Container(
                width: 76,
                height: 76,
                decoration: BoxDecoration(
                  color: K.saffron,
                  shape: BoxShape.circle,
                  border: Border.all(color: K.surface, width: 4),
                ),
                child: Icon(icon, size: 32, color: K.ink),
              ),
            ),
          ],
        ),
      ),
    ),
  );
}
