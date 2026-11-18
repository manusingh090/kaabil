// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../app/session.dart';
import '../app/theme.dart';
import '../ui/widgets.dart';

/// Employer view of verified skills in a district: counts only, small numbers hidden (no student can be identified).
class TalentPoolPage extends StatefulWidget {
  const TalentPoolPage({super.key});

  @override
  State<TalentPoolPage> createState() => _TalentPoolPageState();
}

class _TalentPoolPageState extends State<TalentPoolPage> {
  late final _district = TextEditingController(text: context.session.user?.district ?? '');
  late String _query = _district.text;

  @override
  void dispose() {
    _district.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final isAdmin = context.session.isAdmin;
    return PageBody(
      title: 'Talent pool',
      subtitle: 'Skills that students near you have proven through teacher-approved Gaon Missions. Kaabil shows counts '
          'only; to meet candidates, post an opening and they apply.',
      actions: [
        if (context.session.can(Caps.postListings))
          FilledButton.icon(onPressed: () => context.go('/listings/new'), icon: const Icon(Icons.work_outline), label: const Text('Post an opening')),
      ],
      children: [
        const InfoBanner('Privacy first: no names, phones or photos. Any number below 3 is hidden so no student can be '
            'singled out.', icon: Icons.shield_outlined),
        const SizedBox(height: 16),
        if (isAdmin)
          Padding(
            padding: const EdgeInsets.only(bottom: 16),
            child: Row(children: [
              SizedBox(
                width: 260,
                child: TextField(
                  controller: _district,
                  decoration: const InputDecoration(labelText: 'District', prefixIcon: Icon(Icons.place_outlined), isDense: true),
                  onSubmitted: (v) => setState(() => _query = v.trim()),
                ),
              ),
              const SizedBox(width: 12),
              OutlinedButton(onPressed: () => setState(() => _query = _district.text.trim()), child: const Text('Show')),
            ]),
          ),
        AsyncView<TalentPool>(
          key: ValueKey(_query),
          load: () => context.api.talentPool(district: _query.isEmpty ? null : _query),
          builder: (context, pool, reload) {
            final maxCount = pool.skills.fold<int>(1, (m, s) => [m, s.verified ?? 0, s.declared ?? 0].reduce((a, b) => a > b ? a : b));
            return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Wrap(spacing: 16, runSpacing: 16, children: [
                StatCard(icon: Icons.place_outlined, label: 'District', value: pool.district ?? 'All'),
                StatCard(icon: Icons.school_outlined, label: 'Students on Kaabil', value: '${pool.students}'),
                StatCard(icon: Icons.workspace_premium_outlined, label: 'Hold a Proof of Skill',
                    value: pool.verifiedStudents == null ? 'Fewer than 3' : '${pool.verifiedStudents}', color: StatusColors.good),
              ]),
              const SizedBox(height: 20),
              SectionCard(
                title: 'Skills',
                subtitle: 'Verified = Proof of Skill credential signed after a teacher approved real work. '
                    'Self-described = listed on the student\'s Kaabil Card from their own stories.',
                child: pool.skills.isEmpty
                    ? const Text('No skills recorded yet. They appear as students build Kaabil Cards and complete missions.')
                    : Column(children: [for (final s in pool.skills) _SkillRow(skill: s, max: maxCount)]),
              ),
            ]);
          },
        ),
      ],
    );
  }
}

class _SkillRow extends StatelessWidget {
  const _SkillRow({required this.skill, required this.max});

  final TalentSkill skill;
  final int max;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    Widget bar(int? value, Color color, String label) => Row(children: [
          SizedBox(width: 110, child: Text(label, style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant))),
          Expanded(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(4),
              child: LinearProgressIndicator(value: (value ?? 0) / max, minHeight: 10, color: color,
                  backgroundColor: scheme.surfaceContainerHighest),
            ),
          ),
          SizedBox(width: 90, child: Text(value == null ? '  fewer than 3' : '  $value', style: const TextStyle(fontWeight: FontWeight.w600))),
        ]);
    return Padding(
      padding: const EdgeInsets.only(bottom: 16),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(humanize(skill.name), style: const TextStyle(fontWeight: FontWeight.w700)),
        const SizedBox(height: 6),
        bar(skill.verified, StatusColors.good, 'Verified'),
        const SizedBox(height: 4),
        bar(skill.declared, scheme.primary, 'Self-described'),
      ]),
    );
  }
}
