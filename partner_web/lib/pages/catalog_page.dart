// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../app/session.dart';
import '../app/theme.dart';
import '../ui/widgets.dart';

/// Read-only view of what students see: careers (Career GPS), schemes (Haq) and teacher learning modules.
class CatalogPage extends StatelessWidget {
  const CatalogPage({super.key});

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 3,
      child: PageBody(
        title: 'Catalog',
        subtitle: 'The careers, schemes and lessons students see in the Kaabil app. Spot something wrong? Use "Suggest a fix".',
        actions: [OutlinedButton.icon(onPressed: () => context.go('/data'), icon: const Icon(Icons.edit_note), label: const Text('Suggest a fix'))],
        children: [
          const TabBar(
            isScrollable: true,
            tabAlignment: TabAlignment.start,
            tabs: [
              Tab(icon: Icon(Icons.route_outlined), text: 'Careers'),
              Tab(icon: Icon(Icons.savings_outlined), text: 'Schemes'),
              Tab(icon: Icon(Icons.play_lesson_outlined), text: 'Learning modules'),
            ],
          ),
          const SizedBox(height: 20),
          Builder(builder: (context) {
            final controller = DefaultTabController.of(context);
            return AnimatedBuilder(
              animation: controller,
              builder: (context, _) => switch (controller.index) {
                0 => const _CareersTab(),
                1 => const _SchemesTab(),
                _ => const _ModulesTab(),
              },
            );
          }),
        ],
      ),
    );
  }
}

class _CareersTab extends StatefulWidget {
  const _CareersTab();

  @override
  State<_CareersTab> createState() => _CareersTabState();
}

class _CareersTabState extends State<_CareersTab> {
  String _query = '';

  @override
  Widget build(BuildContext context) {
    return AsyncView<List<Career>>(
      load: context.api.careers,
      builder: (context, careers, _) {
        if (careers.isEmpty) {
          return const EmptyState(icon: Icons.route_outlined, title: 'No careers loaded yet',
              message: 'The data team adds careers to data/careers.csv (NCO 2015, Skill India, PLFS wages).');
        }
        final q = _query.toLowerCase();
        final shown = careers.where((c) => q.isEmpty || c.titleEn.toLowerCase().contains(q) || c.titleHi.contains(_query)).toList();
        return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          SizedBox(
            width: 320,
            child: TextField(
              decoration: const InputDecoration(hintText: 'Search careers', prefixIcon: Icon(Icons.search), isDense: true),
              onChanged: (v) => setState(() => _query = v),
            ),
          ),
          const SizedBox(height: 16),
          ResponsiveGrid(minWidth: 340, children: [
            for (final c in shown)
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Row(children: [
                      Expanded(child: Text(c.titleEn, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16))),
                      StatusChip('${humanize(c.demandTag)} demand',
                          color: c.demandTag == 'high' ? StatusColors.good : c.demandTag == 'low' ? StatusColors.neutral : StatusColors.warn),
                    ]),
                    if (c.titleHi.isNotEmpty) Text(c.titleHi, style: TextStyle(color: Theme.of(context).colorScheme.onSurfaceVariant)),
                    const SizedBox(height: 12),
                    _kv('Training', c.trainMonths == null ? '—' : '${c.trainMonths} months · ${formatInr(c.trainCostInr)}'),
                    _kv('Starting pay', c.entryWageMonthInr == null ? '—' : '${formatInr(c.entryWageMonthInr)} / month'),
                    _kv('After 5 years', c.wage5yMonthInr == null ? '—' : '${formatInr(c.wage5yMonthInr)} / month'),
                    _kv('Needs moving city', c.needsMigration ? 'Yes' : 'No'),
                    if (c.nsqfLevel != null) _kv('NSQF level', '${c.nsqfLevel}'),
                  ]),
                ),
              ),
          ]),
        ]);
      },
    );
  }
}

Widget _kv(String k, String v) => Padding(
      padding: const EdgeInsets.only(bottom: 4),
      child: Row(children: [SizedBox(width: 140, child: Text(k, style: const TextStyle(fontSize: 13))), Expanded(child: Text(v, style: const TextStyle(fontWeight: FontWeight.w600)))]),
    );

class _SchemesTab extends StatelessWidget {
  const _SchemesTab();

  @override
  Widget build(BuildContext context) {
    return AsyncView<List<SchemeSummary>>(
      load: context.api.schemes,
      builder: (context, schemes, _) {
        if (schemes.isEmpty) {
          return const EmptyState(icon: Icons.savings_outlined, title: 'No schemes loaded', message: 'Schemes come from data/schemes.json.');
        }
        return ResponsiveGrid(minWidth: 380, children: [
          for (final s in schemes)
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(s.name, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
                  const SizedBox(height: 6),
                  Text('${formatInr(s.benefitInr)} benefit', style: TextStyle(color: Theme.of(context).colorScheme.primary, fontWeight: FontWeight.w700)),
                  const SizedBox(height: 10),
                  _kv('Deadline', s.deadline == null ? 'Rolling' : _deadline(s.deadline!)),
                  _kv('Last checked', formatDate(s.lastChecked)),
                  if (s.documents.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Wrap(spacing: 6, runSpacing: 6, children: [
                      for (final d in s.documents) Chip(label: Text(humanize(d)), visualDensity: VisualDensity.compact),
                    ]),
                  ],
                  const SizedBox(height: 8),
                  Wrap(spacing: 8, children: [
                    if (s.sourceUrl.startsWith('http'))
                      TextButton.icon(onPressed: () => openLink(s.sourceUrl), icon: const Icon(Icons.description_outlined), label: const Text('Official notice')),
                    if (s.applyUrl.startsWith('http'))
                      TextButton.icon(onPressed: () => openLink(s.applyUrl), icon: const Icon(Icons.open_in_new), label: const Text('Apply portal')),
                  ]),
                ]),
              ),
            ),
        ]);
      },
    );
  }

  String _deadline(DateTime d) {
    final days = daysUntil(d) ?? 0;
    return '${formatDate(d)} (${days < 0 ? 'closed' : days == 0 ? 'today' : '$days days left'})';
  }
}

class _ModulesTab extends StatelessWidget {
  const _ModulesTab();

  @override
  Widget build(BuildContext context) {
    return AsyncView<List<ModuleSummary>>(
      load: context.api.modules,
      builder: (context, modules, _) {
        final published = modules.where((m) => m.status == 'published').toList();
        if (published.isEmpty) {
          return const EmptyState(icon: Icons.play_lesson_outlined, title: 'No published lessons yet',
              message: 'Teachers record a 5-minute lesson in the app; Kaabil turns it into micro lessons and a quiz.');
        }
        return ResponsiveGrid(minWidth: 320, children: [
          for (final m in published)
            Card(
              child: ListTile(
                contentPadding: const EdgeInsets.all(16),
                leading: const CircleAvatar(child: Icon(Icons.play_lesson_outlined)),
                title: Text(m.title, style: const TextStyle(fontWeight: FontWeight.w600)),
                subtitle: Text('${m.lang.toUpperCase()} · ${m.priceInr == 0 ? 'Free' : formatInr(m.priceInr)}'
                    '${m.locked ? '' : ' · ${plural(m.lessonCount, 'lesson')}'}'),
                trailing: StatusChip.forStatus(m.status),
              ),
            ),
        ]);
      },
    );
  }
}
