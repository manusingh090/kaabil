// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:qr_flutter/qr_flutter.dart';

import '../../app/theme.dart';
import '../app.dart';

/// The Kaabil Card: shareable straight away, marked "verified" once the teacher checks it.
class CardScreen extends StatelessWidget {
  const CardScreen({super.key, required this.card});

  final KaabilCardData card;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final link = card.shareCode == null ? null : app.api.cardLink(card.shareCode!).toString();
    return Scaffold(
      appBar: AppBar(title: Text(app.l('Kaabil Card', 'काबिल कार्ड', 'काबिल कार्ड'))),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Card(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(children: [
                      Expanded(child: Text(card.firstName.isEmpty ? 'Kaabil' : card.firstName, style: K.display(30))),
                      _Badge(verified: card.verified),
                    ]),
                    _Section(title: app.l('Strengths', 'खूबियाँ', 'ताकद'), items: card.strengths),
                    _Section(title: app.l('Interests', 'रुचियाँ', 'आवडी'), items: card.interests),
                    _Section(title: app.l('Goals', 'लक्ष्य', 'ध्येय'), items: card.goals),
                    if (card.proudMoment != null) ...[
                      const SizedBox(height: 16),
                      Text(app.l('Proud moment', 'गर्व का पल', 'अभिमानाचा क्षण'),
                          style: const TextStyle(color: K.muted, fontWeight: FontWeight.w600)),
                      const SizedBox(height: 4),
                      Text(card.proudMoment!, style: const TextStyle(fontSize: 16)),
                    ],
                  ],
                ),
              ),
            ),
            if (link != null) ...[
              const SizedBox(height: 20),
              Center(child: QrImageView(data: link, size: 180, backgroundColor: Colors.white)),
              const SizedBox(height: 8),
              SelectableText(link, key: const Key('share-link'), textAlign: TextAlign.center),
              TextButton.icon(
                key: const Key('copy-link'),
                icon: const Icon(Icons.copy),
                label: Text(app.l('Copy link', 'लिंक कॉपी करें', 'लिंक कॉपी करा')),
                onPressed: () async {
                  await Clipboard.setData(ClipboardData(text: link));
                  if (context.mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(content: Text(app.l('Link copied', 'लिंक कॉपी हुआ', 'लिंक कॉपी झाली'))));
                  }
                },
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _Badge extends StatelessWidget {
  const _Badge({required this.verified});

  final bool verified;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    // Status is always an icon plus a word, never colour alone.
    return Container(
      key: Key(verified ? 'badge-verified' : 'badge-waiting'),
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
          color: verified ? K.greenTint : K.amberTint, borderRadius: BorderRadius.circular(20)),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(verified ? Icons.verified : Icons.hourglass_top, size: 18, color: verified ? K.green : K.amber),
        const SizedBox(width: 4),
        Text(
          verified
              ? app.l('Verified by teacher', 'टीचर ने जाँचा', 'शिक्षकांनी तपासले')
              : app.l('Waiting for teacher check', 'टीचर की जाँच बाकी', 'शिक्षकांची तपासणी बाकी'),
          style: TextStyle(color: verified ? K.greenInk : K.amberInk, fontWeight: FontWeight.w600),
        ),
      ]),
    );
  }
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
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(title, style: const TextStyle(color: K.muted, fontWeight: FontWeight.w600)),
        const SizedBox(height: 6),
        Wrap(spacing: 8, runSpacing: 8, children: [for (final item in items) Chip(label: Text(item))]),
      ]),
    );
  }
}
