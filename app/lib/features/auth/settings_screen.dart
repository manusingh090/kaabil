// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/state.dart';
import '../../app/theme.dart';
import '../../ui/widgets.dart';

/// Account, language, what is waiting on the phone, the demo network switch, and sign out.
class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key});

  Future<void> _signOut(BuildContext context, AppState app) async {
    final waiting = app.outbox.waiting.length;
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(app.bi('साइन आउट?', 'Sign out?')),
        content: Text(
          waiting > 0
              ? app.t(
                  '$waiting चीज़ें अभी भेजी नहीं गईं। साइन आउट करने पर वे इस फ़ोन से हट जाएँगी।',
                  '$waiting items have not been sent yet. Signing out removes them from this phone.',
                )
              : app.t('इस फ़ोन से तुम्हारा सेव किया डेटा हट जाएगा।', 'Your saved data will be removed from this phone.'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: Text(app.t('रहने दें', 'Cancel'))),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: waiting > 0 ? K.red : K.blue),
            onPressed: () => Navigator.pop(context, true),
            child: Text(app.t('साइन आउट', 'Sign out')),
          ),
        ],
      ),
    );
    if (ok == true) await app.signOut();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final user = app.user;
    if (user == null) return const SizedBox.shrink();
    return Scaffold(
      body: SafeArea(
        child: PhoneColumn(
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
            children: [
              Row(
                children: [
                  const BackCircle(),
                  const SizedBox(width: 10),
                  Expanded(
                    child: ScreenTitle(title: app.t('मेरा खाता', 'My account'), subtitle: '', size: 22),
                  ),
                ],
              ),
              const SizedBox(height: 16),
              KCard(
                child: Row(
                  children: [
                    CircleAvatar(
                      radius: 26,
                      backgroundColor: K.saffron,
                      child: Text(
                        user.name.isEmpty ? '?' : String.fromCharCodes(user.name.runes.take(1)),
                        style: K.display(22, height: 1),
                      ),
                    ),
                    const SizedBox(width: 14),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(user.name, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 17)),
                          Text(
                            [
                              app.isTeacher ? app.t('शिक्षक', 'Teacher') : app.t('छात्र', 'Student'),
                              if (user.district != null) user.district!,
                            ].join(' · '),
                            style: K.small,
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 16),
              Text(app.bi('भाषा', 'Language'), style: const TextStyle(fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              SegmentedButton<String>(
                segments: const [
                  ButtonSegment(value: 'hi', label: Text('हिंदी')),
                  ButtonSegment(value: 'en', label: Text('English')),
                ],
                selected: {app.lang},
                onSelectionChanged: (s) => app.setLang(s.first),
              ),
              const SizedBox(height: 20),
              Row(
                children: [
                  Expanded(
                    child: Text(
                      app.bi('फ़ोन पर रखी चीज़ें', 'Saved on this phone'),
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                  ),
                  TextButton.icon(
                    onPressed: () async {
                      final sent = await app.sync();
                      if (context.mounted) toast(context, app.t('$sent भेजे', '$sent sent'));
                    },
                    icon: const Icon(Icons.sync_rounded),
                    label: Text(app.t('अभी भेजें', 'Sync now')),
                  ),
                ],
              ),
              if (app.outbox.jobs.isEmpty)
                Text(app.t('सब कुछ सर्वर पर पहुँच गया है।', 'Everything has reached the server.'), style: K.small),
              for (final j in app.outbox.jobs)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: Icon(
                    j.error == null ? Icons.schedule_rounded : Icons.error_rounded,
                    color: j.error == null ? K.amber : K.red,
                  ),
                  title: Text(j.title),
                  subtitle: Text(
                    j.error ?? '${formatDate(j.createdAt)} · ${app.t('भेजना बाकी', 'waiting to send')}',
                    style: K.tiny,
                  ),
                  trailing: j.error == null
                      ? null
                      : IconButton(
                          icon: const Icon(Icons.delete_outline_rounded),
                          tooltip: app.t('हटाएँ', 'Remove'),
                          onPressed: () => app.dropJob(j.id),
                        ),
                ),
              const SizedBox(height: 16),
              KCard(
                dashed: true,
                border: K.lineStrong,
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 2),
                child: SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  value: app.forceOffline,
                  onChanged: app.setForceOffline,
                  secondary: const Icon(Icons.wifi_off_rounded),
                  title: Text(app.t('डेमो: नेटवर्क बंद', 'Demo: turn the network off')),
                  subtitle: Text(app.t('ऑफ़लाइन काम दिखाने के लिए', 'To show how the app works offline'), style: K.tiny),
                ),
              ),
              const SizedBox(height: 8),
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: const Icon(Icons.dns_rounded),
                title: const Text('Server'),
                subtitle: Text(app.server, style: K.tiny),
              ),
              const SizedBox(height: 16),
              OutlinedButton.icon(
                style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(48), foregroundColor: K.red),
                onPressed: () => _signOut(context, app),
                icon: const Icon(Icons.logout_rounded),
                label: Text(app.bi('साइन आउट', 'Sign out')),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
