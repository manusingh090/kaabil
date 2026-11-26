// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:qr_flutter/qr_flutter.dart';

import '../../app/theme.dart';
import '../app.dart';
import '../ui.dart';
import 'profile_screen.dart';
import 'mission_screens.dart';

/// The Kaabil Card: shareable straight away, marked "verified" once the teacher checks it.
class CardScreen extends StatelessWidget {
  const CardScreen({super.key, required this.card});

  final KaabilCardData card;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    // The student's own saved card follows the chosen language; [this.card] until it is loaded.
    final card = app.profile?.card ?? this.card;
    final link = card.shareCode == null ? null : app.api.cardLink(card.shareCode!).toString();
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: ListView(
              padding: const EdgeInsets.only(bottom: 24),
              children: [
                const ScreenHeader(en: 'Your Kaabil Card', hi: 'आपका काबिल कार्ड', mr: 'तुमचे काबिल कार्ड'),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      _BlueCard(card: card, link: link),
                      const SizedBox(height: 16),
                      if (app.profile?.proofs.isNotEmpty ?? false) ...[
                        Container(
                          key: const Key('skill-proofs'),
                          padding: const EdgeInsets.all(14),
                          decoration: BoxDecoration(
                            color: K.surface,
                            border: Border.all(color: K.line),
                            borderRadius: BorderRadius.circular(20),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              Bi('Proof of Skill', 'हुनर का सबूत', 'कौशल्याचा पुरावा', style: K.display(18)),
                              const SizedBox(height: 8),
                              for (final p in app.profile!.proofs) SkillProofTile(proof: p),
                            ],
                          ),
                        ),
                        const SizedBox(height: 16),
                      ],
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                        decoration: BoxDecoration(
                          color: K.surface,
                          border: Border.all(color: K.line),
                          borderRadius: BorderRadius.circular(16),
                        ),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Icon(Icons.info_outline, size: 20, color: K.blue),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Text(
                                app.l(
                                  'Show this card to your family and teachers. If something is wrong, you can change it.',
                                  'यह कार्ड परिवार और टीचर को दिखाइए। कुछ गलत लगे तो आप बदल सकते हैं।',
                                  'हे कार्ड कुटुंबाला आणि शिक्षकांना दाखवा. काही चुकीचे वाटले तर तुम्ही बदलू शकता.',
                                ),
                                style: const TextStyle(fontSize: 14),
                              ),
                            ),
                          ],
                        ),
                      ),
                      if (link != null) ...[
                        const SizedBox(height: 16),
                        FilledButton.icon(
                          key: const Key('copy-link'),
                          icon: const Icon(Icons.link),
                          label: Text(
                            app.l('Copy link to share', 'भेजने के लिए लिंक कॉपी करें', 'पाठवण्यासाठी लिंक कॉपी करा'),
                          ),
                          onPressed: () async {
                            await Clipboard.setData(ClipboardData(text: link));
                            if (context.mounted) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                SnackBar(content: Text(app.l('Link copied', 'लिंक कॉपी हुआ', 'लिंक कॉपी झाली'))),
                              );
                            }
                          },
                        ),
                        const SizedBox(height: 6),
                        SelectableText(
                          link,
                          key: const Key('share-link'),
                          textAlign: TextAlign.center,
                          style: const TextStyle(fontSize: 13, color: K.muted),
                        ),
                      ],
                      const SizedBox(height: 10),
                      OutlinedButton.icon(
                        key: const Key('edit-from-card'),
                        style: OutlinedButton.styleFrom(minimumSize: const Size(44, 52)),
                        icon: const Icon(Icons.edit_outlined),
                        label: Text(app.l('Change my profile', 'प्रोफ़ाइल बदलें', 'प्रोफाइल बदला')),
                        onPressed: () => Navigator.of(
                          context,
                        ).pushReplacement(MaterialPageRoute<void>(builder: (_) => const ProfileScreen())),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _BlueCard extends StatelessWidget {
  const _BlueCard({required this.card, required this.link});

  final KaabilCardData card;
  final String? link;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final name = card.firstName.isEmpty ? 'Kaabil' : card.firstName;
    return Container(
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(color: K.blue, borderRadius: BorderRadius.circular(24)),
      child: Stack(
        children: [
          Positioned(
            right: -40,
            top: -40,
            child: Container(
              width: 160,
              height: 160,
              decoration: const BoxDecoration(color: K.blueSoft, shape: BoxShape.circle),
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Container(
                      width: 64,
                      height: 64,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        color: K.saffron,
                        shape: BoxShape.circle,
                        border: Border.all(color: K.surface, width: 3),
                      ),
                      child: Text(name.characters.first.toUpperCase(), style: K.display(30, height: 1)),
                    ),
                    const SizedBox(width: 14),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(name, style: K.display(26, color: K.surface, height: 1.1)),
                          if (card.studies != null || card.place != null)
                            Padding(
                              padding: const EdgeInsets.only(top: 2),
                              child: Text(
                                [card.studies, card.place].whereType<String>().join(' · '),
                                key: const Key('card-studies'),
                                style: const TextStyle(fontSize: 13, color: K.nightLine),
                              ),
                            ),
                          const SizedBox(height: 6),
                          StatusBadge(verified: card.verified),
                        ],
                      ),
                    ),
                  ],
                ),
                _Section(title: app.l('Strengths', 'खूबियाँ', 'ताकद'), items: card.strengths),
                _Section(title: app.l('Interests', 'रुचियाँ', 'आवडी'), items: card.interests),
                _Section(title: app.l('Goals', 'लक्ष्य', 'ध्येय'), items: card.goals),
                if (card.proudMoment != null) ...[
                  const SizedBox(height: 16),
                  _Label(app.l('Proud moment', 'गर्व का पल', 'अभिमानाचा क्षण')),
                  Text(card.proudMoment!, style: const TextStyle(fontSize: 15, color: K.surface, height: 1.4)),
                ],
                if (link != null) ...[
                  const SizedBox(height: 16),
                  const Divider(color: Color(0xFF3A64B5), height: 1),
                  const SizedBox(height: 14),
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            _Label(
                              app.l(
                                'Scan to check this card',
                                'इस कार्ड को जाँचने के लिए स्कैन करें',
                                'हे कार्ड तपासण्यासाठी स्कॅन करा',
                              ),
                            ),
                            Text(
                              'Kaabil ID ${card.shareCode}',
                              style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700, color: K.surface),
                            ),
                          ],
                        ),
                      ),
                      Container(
                        padding: const EdgeInsets.all(6),
                        decoration: BoxDecoration(color: K.surface, borderRadius: BorderRadius.circular(10)),
                        child: QrImageView(data: link!, size: 96, padding: EdgeInsets.zero),
                      ),
                    ],
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _Label extends StatelessWidget {
  const _Label(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 6),
    child: Text(
      text.toUpperCase(),
      style: const TextStyle(fontSize: 12, letterSpacing: .7, fontWeight: FontWeight.w600, color: K.nightLine),
    ),
  );
}

class _Section extends StatelessWidget {
  const _Section({required this.title, required this.items});

  final String title;
  final List<String> items;

  @override
  Widget build(BuildContext context) {
    if (items.isEmpty) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(top: 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _Label(title),
          Wrap(spacing: 6, runSpacing: 6, children: [for (final item in items) Tag(item, onCard: true)]),
        ],
      ),
    );
  }
}
