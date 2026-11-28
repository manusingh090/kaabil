// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/theme.dart';
import '../app.dart';
import '../ui.dart';
import 'card_screen.dart';
import 'know_me_screen.dart';
import 'mentor_screens.dart';
import 'mission_screens.dart';
import 'module_screens.dart';
import 'money_screens.dart';
import 'profile_screen.dart';

/// The bell on Home with the number of alerts not read yet. A tap opens [AlertsScreen]; the number is
/// fetched again when the student comes back. Alerts are only shown in the app (no push to the phone).
class AlertBell extends StatefulWidget {
  const AlertBell({super.key});

  @override
  State<AlertBell> createState() => _AlertBellState();
}

class _AlertBellState extends State<AlertBell> {
  int _unread = 0;
  bool _started = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started) return;
    _started = true;
    _load();
  }

  Future<void> _load() async {
    try {
      final count = await context.profileState.api.unreadAlerts();
      if (mounted) setState(() => _unread = count);
    } on Exception {
      // No network: the bell just shows no number.
    }
  }

  Future<void> _open() async {
    await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const AlertsScreen()));
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Stack(
      clipBehavior: Clip.none,
      children: [
        RoundButton(
          key: const Key('alert-bell'),
          icon: _unread > 0 ? Icons.notifications_active_outlined : Icons.notifications_outlined,
          tooltip: app.l('Alerts', 'सूचनाएँ', 'सूचना'),
          onPressed: _open,
        ),
        if (_unread > 0)
          Positioned(
            right: -4,
            top: -4,
            child: IgnorePointer(
              child: Container(
                key: const Key('alert-count'),
                constraints: const BoxConstraints(minWidth: 20, minHeight: 20),
                padding: const EdgeInsets.symmetric(horizontal: 5),
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: K.red,
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: K.surface, width: 2),
                ),
                child: Text(
                  _unread > 99 ? '99+' : '$_unread',
                  style: const TextStyle(color: K.surface, fontSize: 11, fontWeight: FontWeight.w700),
                ),
              ),
            ),
          ),
      ],
    );
  }
}

/// Every alert, newest first, in the student's language. Unread ones are bold with a dot. A tap marks
/// it read and opens the screen it is about: the scholarship, the mission, the chat, the group...
class AlertsScreen extends StatefulWidget {
  const AlertsScreen({super.key});

  @override
  State<AlertsScreen> createState() => _AlertsScreenState();
}

class _AlertsScreenState extends State<AlertsScreen> {
  final _items = <NoticeData>[];
  String? _next;
  bool _loading = true;
  bool _more = false;
  String? _error;
  bool _started = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started) return;
    _started = true;
    _load();
  }

  Future<void> _load({bool older = false}) async {
    final app = context.profileState;
    setState(() {
      if (older) {
        _more = true;
      } else {
        _loading = true;
      }
    });
    try {
      final page = await app.api.alerts(before: older ? _next : null, lang: app.lang);
      if (!mounted) return;
      setState(() {
        if (!older) _items.clear();
        _items.addAll(page.items);
        _next = page.nextBefore;
        _error = null;
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) {
        setState(() {
          _loading = false;
          _more = false;
        });
      }
    }
  }

  Future<void> _tap(NoticeData alert) async {
    final app = context.profileState;
    if (alert.unread) {
      try {
        final read = await app.api.readAlert(alert.id, lang: app.lang);
        final at = _items.indexWhere((a) => a.id == alert.id);
        if (mounted && at >= 0) setState(() => _items[at] = read);
      } on ApiException {
        // Opening the screen matters more than the dot.
      }
    }
    final target = alert.target;
    if (target == null || !mounted) return;
    final screen = await _screenFor(target);
    if (screen == null || !mounted) return;
    await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => screen));
  }

  /// The screen an alert opens. When the exact item is gone (a scheme no longer in the check, a chat
  /// left) it opens the list it came from instead.
  Future<Widget?> _screenFor(NoticeTarget target) async {
    final app = context.profileState;
    try {
      switch (target.screen) {
        case 'scheme':
          if (app.eligibility == null) await app.refreshEligibility();
          final check = app.eligibility;
          if (check == null) return const KnowMeScreen(workflow: 'eligibility');
          for (final r in check.results) {
            if (r.schemeId == target.id) return SchemeDetailScreen(result: r);
          }
          return const MoneyResultsScreen();
        case 'mission':
          final data = await app.api.villageMissions(lang: app.lang);
          for (final m in data.missions) {
            if (m.id == target.id) return MissionScreen(mission: m);
          }
          return const MissionsScreen();
        case 'conversation':
          final chats = await app.api.conversations(lang: app.lang);
          for (final c in chats) {
            if (c.id == target.id) return ChatScreen(conversationId: c.id, title: c.title);
          }
          return app.me?.isStudent == true ? const MentorsScreen() : null;
        case 'cohort':
          return target.id == null ? const MentorsScreen() : CohortScreen(cohortId: target.id!);
        case 'card':
          final card = app.profile?.card;
          return card != null ? CardScreen(card: card) : const ProfileScreen();
        case 'mentors':
          return const MentorsScreen();
        case 'job':
          return const MissionsScreen();
        case 'know_me':
          return app.profile != null ? const ProfileScreen() : const KnowMeScreen();
        case 'money':
          return app.eligibility != null ? const MoneyResultsScreen() : const KnowMeScreen(workflow: 'eligibility');
        case 'student':
          return target.id == null ? null : StudentPageScreen(studentId: target.id!);
        case 'missions_to_sign':
          await app.refreshMentor();
          return const MentorMissionsScreen();
        case 'modules':
          return app.isMentor ? const MentorModulesScreen() : const ModulesScreen();
      }
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: RefreshIndicator(
              onRefresh: _load,
              child: ListView(
                padding: const EdgeInsets.only(bottom: 24),
                children: [
                  const ScreenHeader(en: 'Alerts', hi: 'सूचनाएँ', mr: 'सूचना'),
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 20),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        if (_loading)
                          const Padding(
                            padding: EdgeInsets.all(32),
                            child: Center(child: CircularProgressIndicator()),
                          ),
                        if (_error != null) Text(_error!, style: const TextStyle(color: K.red)),
                        if (!_loading && _error == null && _items.isEmpty)
                          Padding(
                            key: const Key('no-alerts'),
                            padding: const EdgeInsets.all(32),
                            child: Text(
                              app.l(
                                'No alerts yet. Deadlines, new missions and messages from mentors show here.',
                                'अभी कोई सूचना नहीं। आख़िरी तारीख़, नए काम और मेंटर के संदेश यहाँ दिखेंगे।',
                                'अजून कोणतीही सूचना नाही. शेवटच्या तारखा, नवीन कामे आणि मेंटरचे संदेश येथे दिसतील.',
                              ),
                              textAlign: TextAlign.center,
                              style: K.small,
                            ),
                          ),
                        for (final a in _items) ...[
                          _AlertTile(alert: a, onTap: () => _tap(a)),
                          const SizedBox(height: 8),
                        ],
                        if (_next != null && !_loading)
                          Center(
                            child: _more
                                ? const Padding(padding: EdgeInsets.all(12), child: CircularProgressIndicator())
                                : TextButton(
                                    key: const Key('older-alerts'),
                                    onPressed: () => _load(older: true),
                                    child: Text(app.l('Show older', 'पुरानी देखें', 'जुन्या पाहा')),
                                  ),
                          ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _AlertTile extends StatelessWidget {
  const _AlertTile({required this.alert, required this.onTap});

  final NoticeData alert;
  final VoidCallback onTap;

  static IconData _icon(String kind) => switch (kind) {
    'deadline' => Icons.event_outlined,
    'mission' => Icons.handyman_outlined,
    'mentor_reply' => Icons.chat_bubble_outline,
    'cohort_join' => Icons.groups_outlined,
    'endorsement' => Icons.verified_outlined,
    'referral' => Icons.work_outline,
    _ => Icons.notifications_outlined,
  };

  @override
  Widget build(BuildContext context) {
    final when = alert.createdAt.toLocal();
    final unread = alert.unread;
    return Material(
      color: unread ? K.blueTint : K.surface,
      borderRadius: BorderRadius.circular(14),
      child: InkWell(
        key: Key('alert-${alert.id}'),
        borderRadius: BorderRadius.circular(14),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: unread ? K.blueTint : K.line),
          ),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(_icon(alert.kind), color: alert.kind == 'deadline' ? K.red : K.blue),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      alert.text,
                      style: TextStyle(
                        fontSize: 15,
                        color: K.ink,
                        fontWeight: unread ? FontWeight.w700 : FontWeight.w400,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      '${when.day.toString().padLeft(2, '0')}/${when.month.toString().padLeft(2, '0')}/${when.year}',
                      style: K.small,
                    ),
                  ],
                ),
              ),
              if (unread)
                Container(
                  key: Key('unread-${alert.id}'),
                  width: 10,
                  height: 10,
                  margin: const EdgeInsets.only(left: 8, top: 6),
                  decoration: const BoxDecoration(color: K.red, shape: BoxShape.circle),
                ),
            ],
          ),
        ),
      ),
    );
  }
}
