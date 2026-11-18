import 'dart:async';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../app/state.dart';
import '../../app/theme.dart';
import '../../ui/widgets.dart';
import 'future_self_sheet.dart';

class _GpsData {
  _GpsData(this.profile, this.rec, this.plan);

  final StudentProfile profile;
  final Recommendation rec;
  final CareerPlan? plan;
}

/// Career GPS: 3 best fits and 2 wildcards from the Kaabil Card, real numbers per career, and a week-by-week plan.
class CareerGpsScreen extends StatelessWidget {
  const CareerGpsScreen({super.key});

  Future<_GpsData> _load(KaabilApi api) async {
    final profile = await api.myProfile();
    final rec = await api.recommend();
    CareerPlan? plan;
    try {
      plan = await api.myPlan();
    } on ApiException catch (_) {}
    return _GpsData(profile, rec, plan);
  }

  @override
  Widget build(BuildContext context) => SafeArea(
    child: PhoneColumn(
      child: Loader<_GpsData>(
        load: () => _load(context.api),
        builder: (context, data, reload) => _GpsBody(data: data, reload: reload),
      ),
    ),
  );
}

class _GpsBody extends StatefulWidget {
  const _GpsBody({required this.data, required this.reload});

  final _GpsData data;
  final Future<void> Function() reload;

  @override
  State<_GpsBody> createState() => _GpsBodyState();
}

class _GpsBodyState extends State<_GpsBody> {
  bool _wild = false;
  String? _picked;
  late CareerPlan? _plan = widget.data.plan;
  bool _planning = false;
  bool _allWeeks = false;
  final Map<String, Career> _details = {};

  List<CareerCard> get _list => _wild ? widget.data.rec.wildcards : widget.data.rec.fits;

  CareerCard? get _selected {
    final list = _list;
    if (list.isEmpty) return null;
    return list.where((c) => c.id == _picked).firstOrNull ??
        (!_wild && _plan != null ? list.where((c) => c.id == _plan!.careerId).firstOrNull : null) ??
        list.first;
  }

  String _name(AppState app, CareerCard c) => app.hindi && c.titleLocal.isNotEmpty ? c.titleLocal : c.title;

  String _months(AppState app, int? m) {
    if (m == null) return '—';
    if (m >= 12 && m % 12 == 0) return app.t('${m ~/ 12} साल', '${m ~/ 12} yr');
    return app.t('$m माह', '$m mo');
  }

  Future<void> _detail(String id) async {
    if (_details.containsKey(id)) return;
    try {
      final c = await context.api.career(id);
      if (mounted) setState(() => _details[id] = c);
    } on ApiException catch (_) {}
  }

  Future<void> _makePlan(CareerCard c) async {
    setState(() => _planning = true);
    try {
      final plan = await context.api.makePlan(c.id);
      if (mounted) setState(() => _plan = plan);
    } on ApiException catch (e) {
      if (mounted) toast(context, e.message);
    } finally {
      if (mounted) setState(() => _planning = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final data = widget.data;
    final sel = _selected;
    if (sel != null) unawaited(_detail(sel.id));

    final header = Row(
      children: [
        Expanded(
          child: ScreenTitle(
            title: app.t('मेरा रास्ता', 'My path'),
            subtitle: app.t('Career GPS · तुम्हारे Kaabil Card से', 'Career GPS · based on your Kaabil Card'),
          ),
        ),
        ListenButton(
          text: () => sel == null
              ? app.t('पहले अपनी कहानी बताओ।', 'Tell your story first.')
              : app.t(
                  '${_name(app, sel)}. ट्रेनिंग ${_months(app, sel.trainMonths)}, खर्च ${formatInr(sel.trainCostInr)}, पहली कमाई ${formatInr(sel.entryWageMonthInr)} महीना।',
                  '${_name(app, sel)}. Training ${_months(app, sel.trainMonths)}, cost ${formatInr(sel.trainCostInr)}, first pay ${formatInr(sel.entryWageMonthInr)} a month.',
                ),
        ),
      ],
    );

    if (!data.profile.hasStory && data.profile.skills.isEmpty) {
      return ListView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 20),
        children: [
          header,
          EmptyState(
            icon: Icons.explore_rounded,
            title: app.bi('पहले अपनी कहानी बताओ', 'Tell your story first'),
            body: app.t('रास्ता तुम्हारी ताकत और पसंद से बनता है।', 'Your path is built from your strengths and interests.'),
            action: FilledButton.icon(
              onPressed: () => context.push('/kahani'),
              icon: const Icon(Icons.mic_rounded),
              label: Text(app.bi('मुझे जानो', 'Know me')),
            ),
          ),
        ],
      );
    }
    if (data.rec.isEmpty) {
      return ListView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 20),
        children: [
          header,
          EmptyState(
            icon: Icons.hourglass_empty_rounded,
            title: app.bi('करियर सूची अभी नहीं आई', 'Career list not loaded yet'),
            body: app.t(
              'सर्वर पर करियर डेटा आते ही यहाँ तुम्हारे रास्ते दिखेंगे।',
              'Your paths will show here as soon as the career data is on the server.',
            ),
            action: OutlinedButton.icon(
              onPressed: widget.reload,
              icon: const Icon(Icons.refresh_rounded),
              label: Text(app.t('फिर देखो', 'Check again')),
            ),
          ),
        ],
      );
    }

    final detail = sel == null ? null : _details[sel.id];
    final planForSel = _plan != null && sel != null && _plan!.careerId == sel.id;
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 16, 20, 20),
      children: [
        header,
        const SizedBox(height: 14),
        Container(
          padding: const EdgeInsets.all(4),
          decoration: BoxDecoration(color: K.track, borderRadius: BorderRadius.circular(22)),
          child: Row(
            children: [
              for (final wild in [false, true])
                Expanded(
                  child: GestureDetector(
                    onTap: () => setState(() {
                      _wild = wild;
                      _picked = null;
                    }),
                    child: AnimatedContainer(
                      duration: const Duration(milliseconds: 150),
                      height: 40,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        color: _wild == wild ? K.surface : Colors.transparent,
                        borderRadius: BorderRadius.circular(18),
                      ),
                      child: Text(
                        wild
                            ? app.bi('${data.rec.wildcards.length} हटके', 'Wildcards')
                            : app.bi('${data.rec.fits.length} सबसे सही', 'Best fits'),
                        style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 14),
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ),
        const SizedBox(height: 14),
        SizedBox(
          height: 112,
          child: _list.isEmpty
              ? Center(child: Text(app.t('अभी कोई हटके रास्ता नहीं', 'No wildcards yet'), style: K.small))
              : ListView.separated(
                  scrollDirection: Axis.horizontal,
                  itemCount: _list.length,
                  separatorBuilder: (_, __) => const SizedBox(width: 10),
                  itemBuilder: (context, i) {
                    final c = _list[i];
                    final picked = sel?.id == c.id;
                    return SizedBox(
                      width: 156,
                      child: KCard(
                        border: picked ? K.blue : K.line,
                        padding: const EdgeInsets.all(12),
                        onTap: () => setState(() => _picked = c.id),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              _name(app, c),
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15, height: 1.25),
                            ),
                            Text(app.hindi ? c.title : c.titleLocal, maxLines: 1, overflow: TextOverflow.ellipsis, style: K.tiny),
                            const Spacer(),
                            Text(
                              _fitLabel(app, c),
                              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: K.green),
                            ),
                          ],
                        ),
                      ),
                    );
                  },
                ),
        ),
        if (sel != null) ...[
          const SizedBox(height: 14),
          KCard(
            radius: 20,
            padding: const EdgeInsets.fromLTRB(16, 14, 16, 12),
            child: Column(
              children: [
                Row(
                  children: [
                    _Stat(label: app.t('ट्रेनिंग', 'Training'), value: _months(app, sel.trainMonths)),
                    _Stat(label: app.t('खर्च', 'Cost'), value: formatInr(sel.trainCostInr)),
                    _Stat(
                      label: app.t('पहली कमाई', 'First pay'),
                      value: sel.entryWageMonthInr == null ? '—' : '${formatInr(sel.entryWageMonthInr)}${app.t('/माह', '/mo')}',
                    ),
                  ],
                ),
                if (sel.reasons.isNotEmpty) ...[
                  const SizedBox(height: 10),
                  for (final r in sel.reasons.take(2))
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Padding(
                          padding: EdgeInsets.only(top: 2),
                          child: Icon(Icons.check_rounded, size: 16, color: K.green),
                        ),
                        const SizedBox(width: 6),
                        Expanded(child: Text(r, style: K.small)),
                      ],
                    ),
                ],
                const SizedBox(height: 6),
                InkWell(
                  onTap: detail == null || detail.sourceUrl.isEmpty
                      ? null
                      : () => launchUrl(Uri.parse(detail.sourceUrl), mode: LaunchMode.externalApplication),
                  child: Text(
                    detail == null || detail.sourceUrl.isEmpty
                        ? app.t('आँकड़े careers.csv से', 'Numbers from careers.csv')
                        : app.t('आँकड़े careers.csv से · स्रोत देखें', 'Numbers from careers.csv · source linked'),
                    textAlign: TextAlign.center,
                    style: TextStyle(fontSize: 11, color: detail?.sourceUrl.isNotEmpty == true ? K.blue : K.muted),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 10),
          OutlinedButton.icon(
            style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(46)),
            onPressed: () => showFutureSelf(context, sel, _name(app, sel)),
            icon: const Icon(Icons.auto_awesome_rounded, color: K.peachInk),
            label: Text(app.bi('भविष्य के खुद से पूछो', 'Ask your future self')),
          ),
          const SizedBox(height: 16),
          Text(app.bi('मेरा प्लान', 'My plan'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
          const SizedBox(height: 8),
          if (planForSel)
            _Timeline(
              plan: _plan!,
              goal: _name(app, sel),
              all: _allWeeks,
              onToggleAll: () => setState(() => _allWeeks = !_allWeeks),
            )
          else
            KCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    _plan == null
                        ? app.t(
                            '${_name(app, sel)} के लिए हफ़्ते-दर-हफ़्ते प्लान बनाओ: फ्री कोर्स, परीक्षा की तारीखें।',
                            'Make a week-by-week plan for ${_name(app, sel)}: free courses and exam dates.',
                          )
                        : app.t(
                            'तुम्हारा प्लान अभी दूसरे रास्ते का है। इसका नया प्लान बनाएँ?',
                            'Your plan is for another path. Make a new one for this?',
                          ),
                    style: const TextStyle(fontSize: 14),
                  ),
                  const SizedBox(height: 12),
                  FilledButton.icon(
                    onPressed: _planning ? null : () => _makePlan(sel),
                    icon: _planning
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                          )
                        : const Icon(Icons.route_rounded),
                    label: Text(app.bi('प्लान बनाओ', 'Make my plan')),
                  ),
                ],
              ),
            ),
        ],
      ],
    );
  }

  String _fitLabel(AppState app, CareerCard c) {
    if (_wild) return app.bi('हटके', 'Wildcard');
    return c.score >= 0.6 ? app.bi('बहुत सही', 'Strong fit') : app.bi('सही', 'Good fit');
  }
}

class _Stat extends StatelessWidget {
  const _Stat({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) => Expanded(
    child: Column(
      children: [
        Text(label, style: K.tiny),
        const SizedBox(height: 2),
        Text(
          value,
          textAlign: TextAlign.center,
          style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15),
        ),
      ],
    ),
  );
}

/// Weeks as a vertical path: done (green), you are here (saffron), later (outline), then the goal.
class _Timeline extends StatelessWidget {
  const _Timeline({required this.plan, required this.goal, required this.all, required this.onToggleAll});

  final CareerPlan plan;
  final String goal;
  final bool all;
  final VoidCallback onToggleAll;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final done = app.doneTasks;
    final current = plan.currentWeekIndex(DateTime.now());
    final from = all ? 0 : (current - 1).clamp(0, plan.weeks.length);
    final to = all ? plan.weeks.length : (current + 3).clamp(0, plan.weeks.length);
    String key(int w, int t) => '${plan.id}:$w:$t';

    final rows = <Widget>[];
    for (var i = from; i < to; i++) {
      final week = plan.weeks[i];
      final allDone =
          week.tasks.isNotEmpty && [for (var t = 0; t < week.tasks.length; t++) done.contains(key(week.week, t))].every((x) => x);
      final state = allDone ? 'done' : (i == current ? 'here' : 'later');
      rows.add(
        _Step(
          state: state,
          label: switch (state) {
            'done' => app.t('हफ़्ता ${week.week} · पूरा', 'Week ${week.week} · Done'),
            'here' => app.t('हफ़्ता ${week.week} · तुम यहाँ हो', 'Week ${week.week} · You are here'),
            _ => app.t('हफ़्ता ${week.week}', 'Week ${week.week}'),
          },
          children: [
            for (var t = 0; t < week.tasks.length; t++)
              _TaskRow(
                task: week.tasks[t],
                done: done.contains(key(week.week, t)),
                onToggle: () => app.toggleTask(key(week.week, t)),
              ),
            for (final m in week.milestones)
              Padding(
                padding: const EdgeInsets.only(top: 2),
                child: Row(
                  children: [
                    const Icon(Icons.event_rounded, size: 16, color: K.peachInk),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(
                        '${m.type == 'exam_apply_by' ? app.t('फ़ॉर्म की आखिरी तारीख', 'Apply by') : app.t('परीक्षा', 'Exam')}: ${m.name} · ${formatDate(m.date)}',
                        style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
                      ),
                    ),
                  ],
                ),
              ),
            if (week.tasks.isEmpty && week.milestones.isEmpty)
              Text(app.t('मिशन करो या पिछला काम दोहराओ', 'Do a mission or revise last week'), style: K.small),
            if (state == 'here')
              InkWell(
                onTap: () => context.go('/missions'),
                child: Padding(
                  padding: const EdgeInsets.only(top: 4),
                  child: Text(
                    app.t('मिशन देखें →', 'See missions →'),
                    style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: K.blue),
                  ),
                ),
              ),
          ],
        ),
      );
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        ...rows,
        Row(
          children: [
            const SizedBox(width: 28, child: Icon(Icons.flag_rounded, color: K.green)),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(app.bi('मंज़िल', 'Goal'), style: K.tiny),
                  Text(goal, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
                ],
              ),
            ),
          ],
        ),
        if (plan.weeks.length > 4)
          TextButton(
            onPressed: onToggleAll,
            child: Text(
              all
                  ? app.t('कम दिखाओ', 'Show less')
                  : app.t('सारे ${plan.weeks.length} हफ़्ते देखो', 'See all ${plan.weeks.length} weeks'),
            ),
          ),
      ],
    );
  }
}

class _Step extends StatelessWidget {
  const _Step({required this.state, required this.label, required this.children});

  final String state;
  final String label;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final dot = switch (state) {
      'done' => Container(
        width: 28,
        height: 28,
        decoration: const BoxDecoration(color: K.green, shape: BoxShape.circle),
        child: const Icon(Icons.check_rounded, color: Colors.white, size: 18),
      ),
      'here' => Container(
        width: 28,
        height: 28,
        decoration: BoxDecoration(
          color: K.saffron,
          shape: BoxShape.circle,
          border: Border.all(color: K.peach, width: 4),
        ),
      ),
      _ => Container(
        width: 28,
        height: 28,
        decoration: BoxDecoration(
          color: K.surface,
          shape: BoxShape.circle,
          border: Border.all(color: K.lineStrong, width: 3),
        ),
      ),
    };
    return IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SizedBox(
            width: 28,
            child: Column(
              children: [
                dot,
                Expanded(
                  child: Container(
                    width: 3,
                    constraints: const BoxConstraints(minHeight: 18),
                    color: state == 'done' ? K.green : K.lineStrong,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Padding(
              padding: const EdgeInsets.only(bottom: 14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    label,
                    style: TextStyle(
                      fontSize: 12,
                      color: state == 'here' ? K.peachInk : K.muted,
                      fontWeight: state == 'here' ? FontWeight.w700 : FontWeight.w400,
                    ),
                  ),
                  ...children,
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _TaskRow extends StatelessWidget {
  const _TaskRow({required this.task, required this.done, required this.onToggle});

  final PlanTask task;
  final bool done;
  final VoidCallback onToggle;

  @override
  Widget build(BuildContext context) => InkWell(
    onTap: onToggle,
    child: Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        children: [
          Icon(done ? Icons.check_box_rounded : Icons.check_box_outline_blank_rounded, size: 20, color: done ? K.green : K.muted),
          const SizedBox(width: 6),
          Expanded(
            child: Text(
              '${task.title}${task.provider.isEmpty ? '' : ' (${task.provider})'} · ${task.hours}h',
              style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, decoration: done ? TextDecoration.lineThrough : null),
            ),
          ),
          if (task.url.isNotEmpty)
            IconButton(
              tooltip: context.app.t('कोर्स खोलें', 'Open course'),
              icon: const Icon(Icons.open_in_new_rounded, size: 18, color: K.blue),
              onPressed: () => launchUrl(Uri.parse(task.url), mode: LaunchMode.externalApplication),
            ),
        ],
      ),
    ),
  );
}
