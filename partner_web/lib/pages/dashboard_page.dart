import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../app/session.dart';
import '../app/theme.dart';
import '../ui/widgets.dart';

class _DashboardData {
  _DashboardData(this.missions, this.listings, this.stats, this.pendingReviews);

  final List<Mission> missions;
  final List<Listing> listings;
  final DistrictStats? stats;
  final int pendingReviews;
}

class DashboardPage extends StatelessWidget {
  const DashboardPage({super.key});

  Future<_DashboardData> _load(BuildContext context) async {
    final api = context.api;
    final admin = context.session.isAdmin;
    final results = await Future.wait<Object?>([
      api.partnerMissions(),
      api.partnerListings(),
      if (admin) api.adminStats(),
      if (admin) api.reviewQueue(),
    ]);
    return _DashboardData(
      results[0] as List<Mission>,
      results[1] as List<Listing>,
      admin ? results[2] as DistrictStats : null,
      admin ? (results[3] as List).length : 0,
    );
  }

  @override
  Widget build(BuildContext context) {
    final user = context.session.user!;
    return PageBody(
      title: 'Namaste, ${user.name}',
      subtitle: user.isAdmin
          ? 'District overview for ${user.district ?? 'your district'}: students, scholarships, missions and money unlocked.'
          : 'Post paid missions and openings for students in ${user.district ?? 'your district'}, and track the response.',
      children: [
        Wrap(spacing: 12, runSpacing: 12, children: [
          FilledButton.icon(onPressed: () => context.go('/missions/new'), icon: const Icon(Icons.add_task), label: const Text('Post a mission')),
          FilledButton.tonalIcon(onPressed: () => context.go('/listings/new'), icon: const Icon(Icons.work_outline), label: const Text('Post an opening')),
          OutlinedButton.icon(onPressed: () => context.go('/eligibility'), icon: const Icon(Icons.fact_check_outlined), label: const Text('Check scheme eligibility')),
          OutlinedButton.icon(onPressed: () => context.go('/verify'), icon: const Icon(Icons.verified_outlined), label: const Text('Verify a credential')),
        ]),
        const SizedBox(height: 24),
        AsyncView<_DashboardData>(
          load: () => _load(context),
          builder: (context, d, reload) => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            if (d.stats != null) ...[
              _DistrictOverview(stats: d.stats!, pendingReviews: d.pendingReviews),
              const SizedBox(height: 28),
            ],
            _PartnerSummary(missions: d.missions, listings: d.listings, isAdmin: d.stats != null),
          ]),
        ),
      ],
    );
  }
}

class _DistrictOverview extends StatelessWidget {
  const _DistrictOverview({required this.stats, required this.pendingReviews});

  final DistrictStats stats;
  final int pendingReviews;

  @override
  Widget build(BuildContext context) {
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text('District overview', style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700)),
      const SizedBox(height: 12),
      Wrap(spacing: 16, runSpacing: 16, children: [
        StatCard(icon: Icons.school_outlined, label: 'Students onboarded', value: '${stats['students_onboarded']}',
            hint: '${stats['profiles_built']} Kaabil Cards built'),
        StatCard(icon: Icons.savings_outlined, label: 'Scholarships found', value: '${stats['scholarships_found']}',
            hint: '${formatInr(stats['scholarship_value_inr'])} a year', color: StatusColors.good),
        StatCard(icon: Icons.send_outlined, label: 'Applications', value: '${stats['applications']}', hint: 'Schemes and openings'),
        StatCard(icon: Icons.assignment_turned_in_outlined, label: 'Missions approved', value: '${stats['missions_approved']}',
            hint: 'of ${stats['missions_posted']} posted'),
        StatCard(icon: Icons.currency_rupee, label: 'Money unlocked', value: formatInr(stats['money_unlocked_inr']),
            hint: 'Scholarships + mission pay', color: StatusColors.good),
        _ReviewCard(pending: pendingReviews),
      ]),
    ]);
  }
}

class _ReviewCard extends StatelessWidget {
  const _ReviewCard({required this.pending});

  final int pending;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(16),
      onTap: () => context.go('/admin/review'),
      child: StatCard(
        icon: Icons.rule,
        label: 'Data changes to review',
        value: '$pending',
        hint: pending == 0 ? 'All caught up' : 'Open review queue →',
        color: pending == 0 ? StatusColors.neutral : StatusColors.warn,
      ),
    );
  }
}

class _PartnerSummary extends StatelessWidget {
  const _PartnerSummary({required this.missions, required this.listings, required this.isAdmin});

  final List<Mission> missions;
  final List<Listing> listings;
  final bool isAdmin;

  @override
  Widget build(BuildContext context) {
    final attempts = missions.fold<int>(0, (s, m) => s + (m.attempts ?? 0));
    final approved = missions.fold<int>(0, (s, m) => s + (m.approved ?? 0));
    final applications = listings.fold<int>(0, (s, l) => s + (l.applications ?? 0));
    final paid = missions.fold<int>(0, (s, m) => s + m.payInr * (m.approved ?? 0));
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text(isAdmin ? 'Missions and openings (all partners)' : 'Your missions and openings',
          style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700)),
      const SizedBox(height: 12),
      Wrap(spacing: 16, runSpacing: 16, children: [
        StatCard(icon: Icons.assignment_outlined, label: 'Missions posted', value: '${missions.length}',
            hint: '${missions.where((m) => m.status == 'open').length} open'),
        StatCard(icon: Icons.groups_outlined, label: 'Student attempts', value: '$attempts', hint: '$approved approved by teachers'),
        StatCard(icon: Icons.payments_outlined, label: 'Paid to students', value: formatInr(paid), hint: 'Credits for under-18s', color: StatusColors.good),
        StatCard(icon: Icons.work_outline, label: 'Openings', value: '${listings.length}', hint: plural(applications, 'application')),
      ]),
      const SizedBox(height: 24),
      ResponsiveGrid(minWidth: 420, children: [
        SectionCard(
          title: 'Recent missions',
          trailing: TextButton(onPressed: () => context.go('/missions'), child: const Text('See all')),
          child: missions.isEmpty
              ? const Text('No missions yet. Post one to get students involved in local work.')
              : Column(children: [
                  for (final m in missions.take(5))
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      leading: const CircleAvatar(child: Icon(Icons.assignment_outlined)),
                      title: Text(m.title, maxLines: 1, overflow: TextOverflow.ellipsis),
                      subtitle: Text('${formatInr(m.payInr)} · ${plural(m.attempts ?? 0, 'attempt')} · ${m.approved ?? 0} approved'),
                      trailing: const Icon(Icons.chevron_right),
                      onTap: () => context.go('/missions/${m.id}'),
                    ),
                ]),
        ),
        SectionCard(
          title: 'Recent openings',
          trailing: TextButton(onPressed: () => context.go('/listings'), child: const Text('See all')),
          child: listings.isEmpty
              ? const Text('No openings yet. Share an apprenticeship, internship or job.')
              : Column(children: [
                  for (final l in listings.take(5))
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      leading: CircleAvatar(child: Icon(listingIcon(l.type))),
                      title: Text(l.title, maxLines: 1, overflow: TextOverflow.ellipsis),
                      subtitle: Text('${humanize(l.type)} · ${plural(l.applications ?? 0, 'application')}'),
                      trailing: const Icon(Icons.chevron_right),
                      onTap: () => context.go('/listings/${l.id}'),
                    ),
                ]),
        ),
      ]),
    ]);
  }
}

IconData listingIcon(String type) => switch (type) {
      'apprenticeship' => Icons.handyman_outlined,
      'internship' => Icons.school_outlined,
      _ => Icons.work_outline,
    };
