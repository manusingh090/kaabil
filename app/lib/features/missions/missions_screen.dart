// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/state.dart';
import '../../app/theme.dart';
import '../../ui/widgets.dart';
import 'mission_status.dart';

class _MissionsData {
  _MissionsData(this.missions, this.attempts, this.wallet, this.skills);

  final List<Mission> missions;
  final List<Attempt> attempts;
  final Wallet? wallet;
  final Set<String> skills;
}

/// Gaon Missions: paid local work that builds skills, checked by the student's teacher.
class MissionsScreen extends StatelessWidget {
  const MissionsScreen({super.key});

  static Future<_MissionsData> _load(KaabilApi api) async {
    final missions = await api.missions();
    final attempts = await api.myAttempts();
    Wallet? wallet;
    var skills = <String>{};
    try {
      wallet = await api.wallet();
    } on ApiException catch (_) {}
    try {
      skills = {for (final s in (await api.myProfile()).skills) s.skillId};
    } on ApiException catch (_) {}
    return _MissionsData(missions, attempts, wallet, skills);
  }

  @override
  Widget build(BuildContext context) => SafeArea(
    child: PhoneColumn(
      child: Loader<_MissionsData>(
        load: () => _load(context.api),
        builder: (context, data, reload) => _MissionsBody(data: data, reload: reload),
      ),
    ),
  );
}

class _MissionsBody extends StatefulWidget {
  const _MissionsBody({required this.data, required this.reload});

  final _MissionsData data;
  final Future<void> Function() reload;

  @override
  State<_MissionsBody> createState() => _MissionsBodyState();
}

class _MissionsBodyState extends State<_MissionsBody> {
  String _filter = 'near';

  int _thisMonth(Wallet? w) {
    if (w == null) return 0;
    final now = DateTime.now();
    return w.entries
        .where(
          (e) => e.kind != 'payout' && e.createdAt != null && e.createdAt!.year == now.year && e.createdAt!.month == now.month,
        )
        .fold(0, (s, e) => s + e.amountInr);
  }

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final data = widget.data;
    final now = DateTime.now();
    // Missions the student is working on come first, then the open ones.
    int rank(Mission m) => stageOf(app, m, data.attempts) == MissionStage.open ? 1 : 0;
    var list = data.missions.toList()..sort((a, b) => rank(a).compareTo(rank(b)));
    list = switch (_filter) {
      'week' => list.where((m) => m.createdAt != null && now.difference(m.createdAt!).inDays <= 7).toList(),
      'mine' => list.where((m) => stageOf(app, m, data.attempts) != MissionStage.open).toList(),
      _ => list,
    };

    return RefreshIndicator(
      onRefresh: () async {
        await app.sync();
        await widget.reload();
      },
      child: ListView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 20),
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Expanded(
                child: ScreenTitle(
                  title: app.t('गाँव मिशन', 'Gaon Missions'),
                  subtitle: app.t('पास का काम, पैसा और हुनर', 'Paid local work that builds your skills'),
                ),
              ),
              Material(
                color: K.greenTint,
                borderRadius: BorderRadius.circular(14),
                child: InkWell(
                  borderRadius: BorderRadius.circular(14),
                  onTap: () => context.push('/wallet'),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.end,
                      children: [
                        Text(app.t('इस महीने', 'This month'), style: const TextStyle(fontSize: 11, color: K.greenInk)),
                        Text(
                          formatInr(_thisMonth(data.wallet)),
                          style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 18, color: K.green),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                for (final (key, label) in [
                  ('near', app.bi('पास में', 'Near me')),
                  ('week', app.t('इस हफ़्ते', 'This week')),
                  ('mine', app.t('मेरे मिशन', 'My missions')),
                ]) ...[
                  ChoiceChip(
                    label: Text(label),
                    selected: _filter == key,
                    onSelected: (_) => setState(() => _filter = key),
                    showCheckmark: false,
                    labelStyle: TextStyle(fontWeight: FontWeight.w600, color: _filter == key ? Colors.white : K.ink),
                    selectedColor: K.blue,
                    backgroundColor: K.surface,
                    side: const BorderSide(color: K.lineStrong),
                    shape: const StadiumBorder(),
                  ),
                  const SizedBox(width: 8),
                ],
              ],
            ),
          ),
          if (list.isEmpty)
            EmptyState(
              icon: Icons.work_outline_rounded,
              title: _filter == 'mine'
                  ? app.bi('अभी कोई मिशन नहीं लिया', 'No missions taken yet')
                  : app.bi('अभी कोई मिशन नहीं', 'No missions right now'),
              body: _filter == 'mine'
                  ? app.t('"पास में" से एक मिशन चुनो।', 'Pick one from "Near me".')
                  : app.t('पंचायत या NGO नया काम डालेंगे तो यहाँ दिखेगा।', 'New work from the panchayat or NGOs will show here.'),
            ),
          for (final m in list) ...[
            const SizedBox(height: 12),
            _MissionCard(
              mission: m,
              stage: stageOf(app, m, data.attempts),
              attempt: latestAttempt(m, data.attempts),
              matchesSkill: m.skillId != null && data.skills.contains(m.skillId),
              onOpen: () async {
                await context.push('/missions/${m.id}');
                await widget.reload();
              },
            ),
          ],
          const SizedBox(height: 16),
          const SavedOnPhone(),
        ],
      ),
    );
  }
}

class _MissionCard extends StatelessWidget {
  const _MissionCard({
    required this.mission,
    required this.stage,
    required this.attempt,
    required this.matchesSkill,
    required this.onOpen,
  });

  final Mission mission;
  final MissionStage stage;
  final Attempt? attempt;
  final bool matchesSkill;
  final VoidCallback onOpen;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final statusLine = switch (stage) {
      MissionStage.checking => app.bi('शिक्षक जाँच रहे हैं', 'Waiting for teacher'),
      MissionStage.saved => app.bi('फ़ोन पर सेव', 'Saved on phone, sends when online'),
      MissionStage.paid => app.bi('मंज़ूर, पैसा मिला', 'Approved and paid'),
      MissionStage.redo => app.bi('शिक्षक ने वापस भेजा', 'Teacher sent it back'),
      MissionStage.accepted => app.bi('चल रहा है', 'In progress'),
      MissionStage.open => null,
    };
    return KCard(
      onTap: onOpen,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (statusLine != null)
                      Text(
                        statusLine,
                        style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w700,
                          color: stage == MissionStage.redo ? K.red : K.blue,
                        ),
                      ),
                    Text(mission.title, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
                    if (matchesSkill)
                      Text(app.bi('तुम्हारी ताकत से जुड़ा', 'Matches your strengths'), style: K.tiny.copyWith(color: K.peachInk)),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              Text(
                formatInr(mission.payInr),
                style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 18, color: K.green),
              ),
            ],
          ),
          if (stage == MissionStage.open) ...[
            if (mission.steps.isNotEmpty) ...[
              const SizedBox(height: 6),
              Row(
                children: [
                  const Icon(Icons.checklist_rounded, size: 16, color: K.muted),
                  const SizedBox(width: 4),
                  Text(app.t('${mission.steps.length} काम', '${mission.steps.length} steps'), style: K.small),
                ],
              ),
            ],
            const SizedBox(height: 10),
            SizedBox(
              width: double.infinity,
              child: OutlinedButton(
                style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(48)),
                onPressed: () async {
                  await app.setAccepted(mission.id, true);
                  onOpen();
                },
                child: Text(app.bi('मिशन लो', 'Accept')),
              ),
            ),
          ] else ...[
            const SizedBox(height: 10),
            StageBar(stage: stage),
            if (attempt != null && stage == MissionStage.checking) ...[
              const SizedBox(height: 10),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                decoration: BoxDecoration(color: K.bg, borderRadius: BorderRadius.circular(12)),
                child: Row(
                  children: [
                    const Icon(Icons.photo_library_rounded, size: 18, color: K.muted),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        app.t(
                          '${attempt!.photoCount} फ़ोटो${attempt!.hasAudio ? ', आवाज़' : ''} भेजे',
                          '${attempt!.photoCount} photos${attempt!.hasAudio ? ', voice note' : ''} sent',
                        ),
                        style: const TextStyle(fontSize: 13),
                      ),
                    ),
                    Text(app.t('शिक्षक के पास', 'With teacher'), style: K.tiny),
                  ],
                ),
              ),
            ],
            if (attempt != null && stage == MissionStage.redo && attempt!.reviewNote.isNotEmpty) ...[
              const SizedBox(height: 8),
              Text('"${attempt!.reviewNote}"', style: const TextStyle(fontSize: 13, fontStyle: FontStyle.italic)),
            ],
          ],
        ],
      ),
    );
  }
}
