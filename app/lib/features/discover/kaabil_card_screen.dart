// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:qr_flutter/qr_flutter.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../app/state.dart';
import '../../app/theme.dart';
import '../../ui/widgets.dart';

class _CardData {
  _CardData(this.profile, this.fits, this.credentials);

  final StudentProfile profile;
  final List<CareerCard> fits;
  final List<Credential> credentials;
}

/// The Kaabil Card: strengths (each backed by the student's own words), top career fits, and a QR that
/// verifies a teacher-approved skill.
class KaabilCardScreen extends StatelessWidget {
  const KaabilCardScreen({super.key});

  Future<_CardData> _load(KaabilApi api) async {
    final profile = await api.myProfile();
    List<CareerCard> fits = const [];
    List<Credential> creds = const [];
    try {
      fits = (await api.recommend()).fits;
    } on ApiException catch (_) {}
    try {
      creds = await api.myCredentials();
    } on ApiException catch (_) {}
    return _CardData(profile, fits, creds);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: PhoneColumn(
        child: Loader<_CardData>(
          load: () => _load(context.api),
          builder: (context, data, reload) => _CardBody(data: data, reload: reload),
        ),
      ),
    ),
  );
}

class _CardBody extends StatelessWidget {
  const _CardBody({required this.data, required this.reload});

  final _CardData data;
  final Future<void> Function() reload;

  String _careerName(AppState app, CareerCard c) => app.hindi && c.titleLocal.isNotEmpty ? c.titleLocal : c.title;

  String _summary(AppState app) {
    final user = app.user!;
    final strengths = data.profile.skills.map((s) => s.label).join(', ');
    final fits = data.fits.map((c) => _careerName(app, c)).join(', ');
    return app.t(
      '${user.name} का Kaabil Card। ताकत: ${strengths.isEmpty ? 'अभी पता नहीं' : strengths}। सबसे सही रास्ते: ${fits.isEmpty ? 'जल्द' : fits}।',
      "${user.name}'s Kaabil Card. Strengths: ${strengths.isEmpty ? 'not yet known' : strengths}. Top fits: ${fits.isEmpty ? 'coming soon' : fits}.",
    );
  }

  Future<void> _share(BuildContext context, AppState app) async {
    final verify = data.credentials.firstOrNull?.verifyUrl;
    final text = '${_summary(app)}${verify == null ? '' : '\n${app.t('जाँचें', 'Verify')}: $verify'}';
    final ok = await launchUrl(
      Uri.parse('https://wa.me/?text=${Uri.encodeComponent(text)}'),
      mode: LaunchMode.externalApplication,
    );
    if (!ok && context.mounted) toast(context, app.t('WhatsApp नहीं खुला', 'Could not open WhatsApp'));
  }

  Future<void> _skillSheet(BuildContext context, AppState app, ProfileSkill skill) async {
    final remove = await showModalBottomSheet<bool>(
      context: context,
      showDragHandle: true,
      builder: (context) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(skill.label, style: K.display(22)),
            const SizedBox(height: 8),
            Text(app.bi('तुमने कहा था', 'You said'), style: K.tiny),
            Text('"${skill.quote}"', style: const TextStyle(fontSize: 15, fontStyle: FontStyle.italic)),
            const SizedBox(height: 16),
            Text(
              app.t(
                'यह ताकत तुम्हारी अपनी बात से मिली है। गलत लगे तो हटा दो।',
                'This strength comes from your own words. Remove it if it is wrong.',
              ),
              style: K.small,
            ),
            const SizedBox(height: 16),
            OutlinedButton.icon(
              onPressed: () => Navigator.pop(context, true),
              icon: const Icon(Icons.delete_outline_rounded),
              label: Text(app.bi('हटाएँ', 'Remove')),
            ),
          ],
        ),
      ),
    );
    if (remove != true) return;
    try {
      await app.api.updateProfile(skills: data.profile.skills.where((s) => s.skillId != skill.skillId).toList());
      await reload();
    } on ApiException catch (e) {
      if (context.mounted) toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final user = app.user!;
    final profile = data.profile;
    final grade = profile.grade;
    final cred = data.credentials.firstOrNull;
    final interests = (profile.interests['text'] as String? ?? '').trim();
    final initial = user.name.isEmpty ? '?' : String.fromCharCodes(user.name.runes.take(1));
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 16, 20, 20),
      children: [
        Row(
          children: [
            const BackCircle(),
            const SizedBox(width: 10),
            Expanded(
              child: ScreenTitle(
                title: app.t('तुम्हारा Kaabil Card', 'Your Kaabil Card'),
                subtitle: app.t('तुम्हारी कहानी से बना', 'Made from your story'),
                size: 22,
              ),
            ),
            ListenButton(text: () => _summary(app)),
          ],
        ),
        const SizedBox(height: 16),
        if (!profile.hasStory && profile.skills.isEmpty)
          EmptyState(
            icon: Icons.record_voice_over_rounded,
            title: app.bi('पहले अपनी कहानी बताओ', 'Tell your story first'),
            body: app.t(
              '4 मिनट बोलो, हम तुम्हारी ताकत ढूँढकर कार्ड बनाएँगे।',
              'Talk for 4 minutes and we will find your strengths for the card.',
            ),
            action: FilledButton.icon(
              onPressed: () => context.push('/kahani'),
              icon: const Icon(Icons.mic_rounded),
              label: Text(app.bi('कहानी शुरू करो', 'Start my story')),
            ),
          )
        else ...[
          ClipRRect(
            borderRadius: BorderRadius.circular(24),
            child: Container(
              color: K.blue,
              padding: const EdgeInsets.all(20),
              child: Stack(
                clipBehavior: Clip.none,
                children: [
                  Positioned(
                    right: -60,
                    top: -60,
                    child: Container(
                      width: 160,
                      height: 160,
                      decoration: const BoxDecoration(color: K.blueSoft, shape: BoxShape.circle),
                    ),
                  ),
                  Column(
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
                              border: Border.all(color: Colors.white, width: 3),
                            ),
                            child: Text(initial, style: K.display(30, height: 1)),
                          ),
                          const SizedBox(width: 14),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(user.name, style: K.display(24, color: Colors.white, height: 1.1)),
                                Text(
                                  [
                                    if (grade != null) app.t('कक्षा $grade', 'Class $grade'),
                                    if (user.district != null) user.district!,
                                  ].join(' · '),
                                  style: TextStyle(color: Colors.white.withValues(alpha: .9), fontSize: 13),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 16),
                      _CardLabel(app.bi('ताकत', 'Strengths')),
                      if (profile.skills.isEmpty)
                        Text(
                          interests.isEmpty ? app.t('और बताओ तो ताकत दिखेंगी', 'Tell a bit more to see strengths') : interests,
                          style: const TextStyle(color: Colors.white, fontSize: 14),
                        )
                      else
                        Wrap(
                          spacing: 6,
                          runSpacing: 6,
                          children: [
                            for (final s in profile.skills)
                              Pill(s.label, bg: Colors.white, fg: K.blue, onTap: () => _skillSheet(context, app, s)),
                          ],
                        ),
                      const SizedBox(height: 16),
                      Row(
                        crossAxisAlignment: CrossAxisAlignment.end,
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                _CardLabel(app.bi('सबसे सही रास्ते', 'Top fits')),
                                if (data.fits.isEmpty)
                                  Text(
                                    app.t('करियर सूची जल्द आएगी', 'Career list coming soon'),
                                    style: const TextStyle(color: Colors.white, fontSize: 14),
                                  )
                                else
                                  for (var i = 0; i < data.fits.length; i++)
                                    Text(
                                      '${i + 1}. ${_careerName(app, data.fits[i])}',
                                      style: const TextStyle(color: Colors.white, fontSize: 14, height: 1.6),
                                    ),
                              ],
                            ),
                          ),
                          if (cred != null) ...[
                            const SizedBox(width: 16),
                            Container(
                              width: 92,
                              height: 92,
                              padding: const EdgeInsets.all(6),
                              decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(10)),
                              child: Semantics(
                                label: app.t('इस कार्ड की जाँच का QR', 'QR code to verify this card'),
                                child: QrImageView(data: cred.verifyUrl, padding: EdgeInsets.zero),
                              ),
                            ),
                          ],
                        ],
                      ),
                      const SizedBox(height: 12),
                      Container(height: 1, color: const Color(0xFF3A64B5)),
                      const SizedBox(height: 12),
                      Row(
                        children: [
                          const Icon(Icons.verified_user_rounded, color: Colors.white, size: 16),
                          const SizedBox(width: 6),
                          Expanded(
                            child: Text(
                              cred != null
                                  ? 'Kaabil ID ${_kaabilId(user.id)} · ${app.t('स्कैन करके जाँचें: ${cred.skillName}', 'Scan to verify: ${cred.skillName}')}'
                                  : 'Kaabil ID ${_kaabilId(user.id)} · ${app.t('मिशन पूरा करो, प्रमाणपत्र मिलेगा', 'Finish a mission to earn a verified skill')}',
                              style: TextStyle(color: Colors.white.withValues(alpha: .9), fontSize: 12),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 16),
          KCard(
            radius: 16,
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(Icons.family_restroom_rounded, color: K.peachInk),
                const SizedBox(width: 10),
                Expanded(
                  child: Text.rich(
                    TextSpan(
                      children: [
                        TextSpan(
                          text: app.t(
                            'यह कार्ड माता-पिता और शिक्षक को दिखाओ। गलत लगे तो ताकत पर दबाकर बदल सकते हो। ',
                            'Show it to family and teachers. Tap a strength to change it. ',
                          ),
                        ),
                        TextSpan(
                          text: app.t(
                            'Show it to family and teachers. You can change anything.',
                            'यह कार्ड माता-पिता और शिक्षक को दिखाओ।',
                          ),
                          style: K.small,
                        ),
                      ],
                    ),
                    style: const TextStyle(fontSize: 14),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          BigButton(
            label: app.bi('WhatsApp पर भेजें', 'Share'),
            icon: Icons.share_rounded,
            color: K.green,
            onPressed: () => _share(context, app),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: OutlinedButton.icon(
                  style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(50)),
                  onPressed: () => context.push('/kahani'),
                  icon: const Icon(Icons.mic_rounded),
                  label: Text(app.bi('और बताओ', 'Tell more')),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: FilledButton(
                  style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
                  onPressed: () => context.go('/path'),
                  child: Text(app.bi('रास्ता देखें', 'My path')),
                ),
              ),
            ],
          ),
        ],
      ],
    );
  }

  static String _kaabilId(String id) => 'KB-${id.replaceAll('-', '').substring(0, 4).toUpperCase()}';
}

class _CardLabel extends StatelessWidget {
  const _CardLabel(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 6),
    child: Text(text.toUpperCase(), style: TextStyle(color: Colors.white.withValues(alpha: .8), fontSize: 12, letterSpacing: .7)),
  );
}
