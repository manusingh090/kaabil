// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:go_router/go_router.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../app/session.dart';
import '../ui/widgets.dart';

// ---------------------------------------------------------------- list

class MissionsPage extends StatefulWidget {
  const MissionsPage({super.key});

  @override
  State<MissionsPage> createState() => _MissionsPageState();
}

class _MissionsPageState extends State<MissionsPage> {
  String _filter = 'all';
  String _query = '';

  @override
  Widget build(BuildContext context) {
    return PageBody(
      title: 'Gaon Missions',
      subtitle: 'Small paid local tasks. Students capture photos and voice offline. Their teacher approves the work, '
          'and the student earns a signed Proof of Skill plus the pay (learning credits if under 18).',
      actions: [FilledButton.icon(onPressed: () => context.go('/missions/new'), icon: const Icon(Icons.add), label: const Text('New mission'))],
      children: [
        AsyncView<List<Mission>>(
          load: context.api.partnerMissions,
          builder: (context, missions, reload) {
            if (missions.isEmpty) {
              return EmptyState(
                icon: Icons.assignment_outlined,
                title: 'No missions yet',
                message: 'Example: "Photograph the village water tank and record any leaks", paid ₹150.',
                action: FilledButton(onPressed: () => context.go('/missions/new'), child: const Text('Post your first mission')),
              );
            }
            final shown = missions
                .where((m) => _filter == 'all' || m.status == _filter)
                .where((m) => _query.isEmpty || m.title.toLowerCase().contains(_query.toLowerCase()))
                .toList();
            return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Wrap(spacing: 12, runSpacing: 12, crossAxisAlignment: WrapCrossAlignment.center, children: [
                SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'all', label: Text('All')),
                    ButtonSegment(value: 'open', label: Text('Open')),
                    ButtonSegment(value: 'closed', label: Text('Closed')),
                  ],
                  selected: {_filter},
                  onSelectionChanged: (s) => setState(() => _filter = s.first),
                ),
                SizedBox(
                  width: 280,
                  child: TextField(
                    decoration: const InputDecoration(hintText: 'Search missions', prefixIcon: Icon(Icons.search), isDense: true),
                    onChanged: (v) => setState(() => _query = v),
                  ),
                ),
                IconButton(tooltip: 'Refresh', onPressed: reload, icon: const Icon(Icons.refresh)),
              ]),
              const SizedBox(height: 16),
              if (shown.isEmpty) const Text('No missions match.'),
              ResponsiveGrid(minWidth: 360, children: [for (final m in shown) _MissionCard(mission: m)]),
            ]);
          },
        ),
      ],
    );
  }
}

class _MissionCard extends StatelessWidget {
  const _MissionCard({required this.mission});

  final Mission mission;

  @override
  Widget build(BuildContext context) {
    final m = mission;
    final scheme = Theme.of(context).colorScheme;
    final attempts = m.attempts ?? 0;
    final approved = m.approved ?? 0;
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => context.go('/missions/${m.id}'),
        child: Padding(
          padding: const EdgeInsets.all(18),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              StatusChip.forStatus(m.status),
              const Spacer(),
              Text(formatInr(m.payInr), style: TextStyle(fontWeight: FontWeight.w800, fontSize: 18, color: scheme.primary)),
            ]),
            const SizedBox(height: 12),
            Text(m.title, maxLines: 2, overflow: TextOverflow.ellipsis,
                style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600)),
            const SizedBox(height: 6),
            Text('${m.district} · ${plural(m.steps.length, 'step')} · posted ${formatDate(m.createdAt?.toLocal())}',
                style: TextStyle(color: scheme.onSurfaceVariant, fontSize: 13)),
            const SizedBox(height: 14),
            Row(children: [
              Icon(Icons.groups_outlined, size: 18, color: scheme.onSurfaceVariant),
              const SizedBox(width: 6),
              Text(plural(attempts, 'attempt')),
              const SizedBox(width: 16),
              Icon(Icons.check_circle_outline, size: 18, color: scheme.onSurfaceVariant),
              const SizedBox(width: 6),
              Text('$approved approved'),
            ]),
            const SizedBox(height: 8),
            ClipRRect(
              borderRadius: BorderRadius.circular(4),
              child: LinearProgressIndicator(value: attempts == 0 ? 0 : approved / attempts, minHeight: 6),
            ),
          ]),
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------- new mission

class NewMissionPage extends StatefulWidget {
  const NewMissionPage({super.key, this.templateId});

  /// Pre-fill from a ready-made task (data/missions.json), e.g. from the panchayat dashboard.
  final String? templateId;

  @override
  State<NewMissionPage> createState() => _NewMissionPageState();
}

class _NewMissionPageState extends State<NewMissionPage> {
  final _form = GlobalKey<FormState>();
  final _title = TextEditingController();
  final _description = TextEditingController();
  late final _district = TextEditingController(text: context.session.user?.district ?? '');
  final _pay = TextEditingController(text: '150');
  final List<TextEditingController> _steps = [TextEditingController(), TextEditingController()];
  String? _skillId;
  bool _saving = false;
  late final Future<List<Skill>> _skills = context.api.skills();
  List<MissionTemplate> _templates = const [];
  String? _appliedTemplate;
  int _formVersion = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      if (!mounted || !context.session.can(Caps.missionTemplates)) return;
      try {
        final templates = await context.api.missionTemplates();
        if (!mounted) return;
        setState(() => _templates = templates);
        final wanted = templates.where((t) => t.id == widget.templateId).firstOrNull;
        if (wanted != null) _apply(wanted);
      } on ApiException {
        // Templates are a convenience; the form works without them.
      }
    });
  }

  void _apply(MissionTemplate t) {
    setState(() {
      _title.text = t.title;
      _description.text = t.description;
      _pay.text = '${t.payInr}';
      _skillId = t.skillId;
      for (final c in _steps) {
        c.dispose();
      }
      _steps
        ..clear()
        ..addAll([for (final s in t.steps) TextEditingController(text: s)]);
      if (_steps.isEmpty) _steps.add(TextEditingController());
      _appliedTemplate = t.id;
      _formVersion++; // rebuilds the skill dropdown with the template's skill
    });
  }

  @override
  void dispose() {
    for (final c in [_title, _description, _district, _pay, ..._steps]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_form.currentState!.validate()) return;
    setState(() => _saving = true);
    try {
      final mission = await context.api.createMission(MissionDraft(
        title: _title.text.trim(),
        description: _description.text.trim(),
        district: _district.text.trim(),
        payInr: int.tryParse(_pay.text) ?? 0,
        skillId: _skillId,
        steps: [for (final s in _steps) if (s.text.trim().isNotEmpty) s.text.trim()],
      ));
      if (!mounted) return;
      showSnack(context, 'Mission posted. Students in ${mission.district} can see it now.');
      context.go('/missions/${mission.id}');
    } on ApiException catch (e) {
      if (mounted) showSnack(context, e.message, error: true);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final wide = MediaQuery.sizeOf(context).width >= 1200;
    final form = Form(
      key: _form,
      child: SectionCard(
        title: 'Mission details',
        subtitle: 'Write it the way you would explain it to a Class 10 student.',
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          if (_templates.isNotEmpty) ...[
            Text('Start from a ready-made task', style: Theme.of(context).textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            Wrap(spacing: 8, runSpacing: 8, children: [
              for (final t in _templates)
                ChoiceChip(
                  label: Text(t.title.split(' ').take(5).join(' ')),
                  selected: _appliedTemplate == t.id,
                  onSelected: (_) => _apply(t),
                ),
            ]),
            const SizedBox(height: 20),
          ],
          TextFormField(
            controller: _title,
            decoration: const InputDecoration(labelText: 'What should the student do?', hintText: 'Photograph the village water tank and record its condition'),
            validator: (v) => (v ?? '').trim().length < 3 ? 'Give the mission a short title' : null,
            onChanged: (_) => setState(() {}),
          ),
          const SizedBox(height: 16),
          TextFormField(
            controller: _description,
            maxLines: 3,
            decoration: const InputDecoration(labelText: 'Why it matters (optional)', hintText: 'Helps the panchayat plan repairs before summer.'),
            onChanged: (_) => setState(() {}),
          ),
          const SizedBox(height: 16),
          Wrap(spacing: 16, runSpacing: 16, children: [
            SizedBox(
              width: 240,
              child: TextFormField(
                controller: _district,
                decoration: const InputDecoration(labelText: 'District', prefixIcon: Icon(Icons.place_outlined)),
                validator: (v) => (v ?? '').trim().isEmpty ? 'Required' : null,
                onChanged: (_) => setState(() {}),
              ),
            ),
            SizedBox(
              width: 200,
              child: TextFormField(
                controller: _pay,
                keyboardType: TextInputType.number,
                inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                decoration: const InputDecoration(labelText: 'Pay', prefixText: '₹ ', helperText: '0 for volunteer work'),
                validator: (v) => (int.tryParse(v ?? '') ?? -1) < 0 ? 'Enter an amount' : null,
                onChanged: (_) => setState(() {}),
              ),
            ),
          ]),
          const SizedBox(height: 16),
          FutureBuilder<List<Skill>>(
            future: _skills,
            builder: (context, snap) => DropdownButtonFormField<String?>(
              key: ValueKey('skill-$_formVersion-${snap.hasData}'),
              initialValue: (snap.data ?? const <Skill>[]).any((s) => s.id == _skillId) ? _skillId : null,
              isExpanded: true,
              decoration: const InputDecoration(
                labelText: 'Skill the student proves',
                helperText: 'When the teacher approves, the student gets a signed Proof of Skill for this skill.',
                helperMaxLines: 2,
              ),
              items: [
                const DropdownMenuItem(value: null, child: Text('No skill (no credential)')),
                for (final s in snap.data ?? const <Skill>[])
                  DropdownMenuItem(value: s.id, child: Text(s.nameHi.isEmpty ? s.nameEn : '${s.nameEn} · ${s.nameHi}')),
              ],
              onChanged: (v) => setState(() => _skillId = v),
            ),
          ),
          const SizedBox(height: 24),
          Text('Steps (one photo each)', style: Theme.of(context).textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          for (var i = 0; i < _steps.length; i++)
            Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: Row(children: [
                CircleAvatar(radius: 14, child: Text('${i + 1}', style: const TextStyle(fontSize: 12))),
                const SizedBox(width: 12),
                Expanded(
                  child: TextFormField(
                    controller: _steps[i],
                    decoration: InputDecoration(hintText: i == 0 ? 'Photo of the tank from the front' : 'Next step', isDense: true),
                    onChanged: (_) => setState(() {}),
                  ),
                ),
                IconButton(
                  tooltip: 'Remove step',
                  onPressed: _steps.length <= 1 ? null : () => setState(() => _steps.removeAt(i).dispose()),
                  icon: const Icon(Icons.remove_circle_outline),
                ),
              ]),
            ),
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton.icon(
              onPressed: _steps.length >= 10 ? null : () => setState(() => _steps.add(TextEditingController())),
              icon: const Icon(Icons.add),
              label: const Text('Add a step'),
            ),
          ),
          const SizedBox(height: 20),
          Row(children: [
            FilledButton.icon(
              onPressed: _saving ? null : _submit,
              icon: _saving ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.send),
              label: const Text('Post mission'),
            ),
            const SizedBox(width: 12),
            TextButton(onPressed: () => context.go('/missions'), child: const Text('Cancel')),
          ]),
        ]),
      ),
    );

    final preview = SectionCard(
      title: 'How students will see it',
      child: _StudentPreview(
        title: _title.text,
        description: _description.text,
        pay: int.tryParse(_pay.text) ?? 0,
        steps: [for (final s in _steps) if (s.text.trim().isNotEmpty) s.text.trim()],
      ),
    );

    return PageBody(
      title: 'New Gaon Mission',
      subtitle: 'Students who take it capture the evidence offline, and their teacher checks it before anyone is paid.',
      children: [
        if (wide)
          Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Expanded(flex: 3, child: form),
            const SizedBox(width: 20),
            Expanded(flex: 2, child: preview),
          ])
        else ...[form, const SizedBox(height: 20), preview],
      ],
    );
  }
}

class _StudentPreview extends StatelessWidget {
  const _StudentPreview({required this.title, required this.description, required this.pay, required this.steps});

  final String title;
  final String description;
  final int pay;
  final List<String> steps;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Center(
      child: Container(
        width: 300,
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(28),
          border: Border.all(color: scheme.outlineVariant, width: 6),
          color: scheme.surface,
        ),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Icon(Icons.assignment, color: scheme.primary),
            const SizedBox(width: 8),
            const Text('Gaon Mission', style: TextStyle(fontWeight: FontWeight.w700)),
            const Spacer(),
            Chip(label: Text(formatInr(pay)), visualDensity: VisualDensity.compact),
          ]),
          const SizedBox(height: 8),
          Text(title.isEmpty ? 'Mission title' : title, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
          if (description.isNotEmpty) ...[const SizedBox(height: 6), Text(description, style: TextStyle(color: scheme.onSurfaceVariant))],
          const SizedBox(height: 12),
          for (final (i, s) in steps.indexed)
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: Row(children: [
                Icon(Icons.photo_camera_outlined, size: 18, color: scheme.primary),
                const SizedBox(width: 8),
                Expanded(child: Text('${i + 1}. $s')),
              ]),
            ),
          const SizedBox(height: 8),
          const FilledButton(onPressed: null, child: Text('Start mission')),
        ]),
      ),
    );
  }
}

// ---------------------------------------------------------------- detail

class MissionDetailPage extends StatelessWidget {
  const MissionDetailPage({super.key, required this.id});

  final String id;

  @override
  Widget build(BuildContext context) {
    final api = context.api;
    return AsyncView<(Mission, List<Attempt>, List<Skill>)>(
      load: () async => (await api.mission(id), await api.missionAttempts(id), await api.skills()),
      builder: (context, data, reload) {
        final (m, attempts, skills) = data;
        final skill = skills.where((s) => s.id == m.skillId).firstOrNull;
        int count(String s) => attempts.where((a) => a.teacherStatus == s).length;
        return PageBody(
          title: m.title,
          subtitle: m.description.isEmpty ? null : m.description,
          actions: [
            OutlinedButton.icon(onPressed: () => context.go('/missions'), icon: const Icon(Icons.arrow_back), label: const Text('All missions')),
            IconButton(tooltip: 'Refresh', onPressed: reload, icon: const Icon(Icons.refresh)),
          ],
          children: [
            Card(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: Wrap(spacing: 24, runSpacing: 16, children: [
                  InfoTile(icon: Icons.currency_rupee, label: 'Pay per approved attempt', value: formatInr(m.payInr)),
                  InfoTile(icon: Icons.place_outlined, label: 'District', value: m.district),
                  InfoTile(icon: Icons.workspace_premium_outlined, label: 'Proof of Skill', value: skill?.nameEn ?? 'None'),
                  InfoTile(icon: Icons.event_outlined, label: 'Posted', value: formatDate(m.createdAt?.toLocal())),
                  InfoTile(icon: Icons.flag_outlined, label: 'Status', value: humanize(m.status)),
                ]),
              ),
            ),
            const SizedBox(height: 20),
            ResponsiveGrid(minWidth: 420, children: [
              SectionCard(
                title: 'Steps',
                child: m.steps.isEmpty
                    ? const Text('No steps listed.')
                    : Column(children: [
                        for (final (i, s) in m.steps.indexed)
                          ListTile(contentPadding: EdgeInsets.zero, leading: CircleAvatar(radius: 14, child: Text('${i + 1}')), title: Text(s)),
                      ]),
              ),
              SectionCard(
                title: 'Progress',
                child: Wrap(spacing: 16, runSpacing: 16, children: [
                  StatCard(icon: Icons.groups_outlined, label: 'Attempts', value: '${attempts.length}'),
                  StatCard(icon: Icons.schedule, label: 'Waiting for teacher', value: '${count('pending')}'),
                  StatCard(icon: Icons.check_circle_outline, label: 'Approved', value: '${count('approved')}', hint: '${formatInr(count('approved') * m.payInr)} paid'),
                ]),
              ),
            ]),
            const SizedBox(height: 20),
            SectionCard(
              title: 'Student attempts',
              subtitle: 'Teachers review attempts in the Kaabil app. Student names and photos are hidden here to protect minors.',
              child: attempts.isEmpty
                  ? const Text('No attempts yet. Students see open missions in their district on the Kaabil app.')
                  : Column(children: [for (final a in attempts) _AttemptRow(attempt: a)]),
            ),
          ],
        );
      },
    );
  }
}

class _AttemptRow extends StatelessWidget {
  const _AttemptRow({required this.attempt});

  final Attempt attempt;

  @override
  Widget build(BuildContext context) {
    final a = attempt;
    final scheme = Theme.of(context).colorScheme;
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(border: Border.all(color: scheme.outlineVariant), borderRadius: BorderRadius.circular(12)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Wrap(spacing: 10, runSpacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: [
          Text(shortId(a.userId), style: const TextStyle(fontWeight: FontWeight.w700)),
          Text(formatDate(a.createdAt?.toLocal()), style: TextStyle(color: scheme.onSurfaceVariant)),
          StatusChip.forStatus(a.checkStatus),
          StatusChip.forStatus(a.teacherStatus),
          Chip(avatar: const Icon(Icons.photo_outlined, size: 16), label: Text(plural(a.photoCount, 'photo')), visualDensity: VisualDensity.compact),
          if (a.hasAudio) const Chip(avatar: Icon(Icons.mic_none, size: 16), label: Text('Voice note'), visualDensity: VisualDensity.compact),
        ]),
        if (a.transcript.isNotEmpty) ...[
          const SizedBox(height: 8),
          Text('"${a.transcript}"', style: const TextStyle(fontStyle: FontStyle.italic)),
        ],
        if (a.reviewNote.isNotEmpty) ...[
          const SizedBox(height: 6),
          Text('Teacher: ${a.reviewNote}', style: TextStyle(color: scheme.onSurfaceVariant)),
        ],
      ]),
    );
  }
}
