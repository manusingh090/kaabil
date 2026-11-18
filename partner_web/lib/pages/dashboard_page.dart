// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../app/session.dart';
import '../app/theme.dart';
import '../ui/widgets.dart';

/// One dashboard per organisation: each sees its own work first.
class DashboardPage extends StatelessWidget {
  const DashboardPage({super.key});

  @override
  Widget build(BuildContext context) {
    final user = context.session.user!;
    return switch ((user.role, user.partnerType)) {
      ('admin', _) => const _AdminDashboard(),
      (_, 'panchayat') => const _PanchayatDashboard(),
      (_, 'ngo') => const _NgoDashboard(),
      (_, 'employer') => const _EmployerDashboard(),
      _ => const _AdminDashboard(),
    };
  }
}

String _districtOf(BuildContext context) => context.session.user?.district ?? 'your district';

// ---------------------------------------------------------------- Gram Panchayat

class _PanchayatData {
  _PanchayatData(this.missions, this.templates, this.schemes);

  final List<Mission> missions;
  final List<MissionTemplate> templates;
  final List<SchemeSummary> schemes;
}

class _PanchayatDashboard extends StatelessWidget {
  const _PanchayatDashboard();

  @override
  Widget build(BuildContext context) {
    final api = context.api;
    return PageBody(
      title: 'Namaste, ${context.session.user!.name}',
      subtitle: 'Village work for the youth of ${_districtOf(context)}: post small paid tasks, see them done, and help '
          'families claim scholarships before deadlines pass.',
      children: [
        Wrap(spacing: 12, runSpacing: 12, children: [
          FilledButton.icon(onPressed: () => context.go('/missions/new'), icon: const Icon(Icons.add_task), label: const Text('Post a village task')),
          OutlinedButton.icon(onPressed: () => context.go('/eligibility'), icon: const Icon(Icons.family_restroom_outlined), label: const Text('Help a family with schemes')),
        ]),
        const SizedBox(height: 24),
        AsyncView<_PanchayatData>(
          load: () async => _PanchayatData(await api.partnerMissions(), await api.missionTemplates(), await api.schemes()),
          builder: (context, d, _) {
            final attempts = d.missions.fold<int>(0, (s, m) => s + (m.attempts ?? 0));
            final approved = d.missions.fold<int>(0, (s, m) => s + (m.approved ?? 0));
            final paid = d.missions.fold<int>(0, (s, m) => s + m.payInr * (m.approved ?? 0));
            final soon = _closingSoon(d.schemes, 45);
            return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Wrap(spacing: 16, runSpacing: 16, children: [
                StatCard(icon: Icons.handyman_outlined, label: 'Village tasks posted', value: '${d.missions.length}',
                    hint: '${d.missions.where((m) => m.status == 'open').length} open now'),
                StatCard(icon: Icons.groups_outlined, label: 'Youth who took part', value: '$attempts', hint: '$approved approved by teachers'),
                StatCard(icon: Icons.payments_outlined, label: 'Paid to village youth', value: formatInr(paid),
                    hint: 'Learning credits for under-18s', color: StatusColors.good),
                StatCard(icon: Icons.event_outlined, label: 'Scheme deadlines', value: '${soon.length}', hint: 'in the next 45 days',
                    color: soon.isEmpty ? StatusColors.neutral : StatusColors.warn),
              ]),
              const SizedBox(height: 24),
              if (d.templates.isNotEmpty) ...[
                SectionCard(
                  title: 'Start from a ready-made task',
                  subtitle: 'Tested village tasks. Pick one, adjust the pay, and post it.',
                  child: Wrap(spacing: 12, runSpacing: 12, children: [
                    for (final t in d.templates)
                      ActionChip(
                        avatar: const Icon(Icons.bolt, size: 18),
                        label: Text('${t.title.split(' ').take(6).join(' ')}… · ${formatInr(t.payInr)}'),
                        onPressed: () => context.go('/missions/new?template=${t.id}'),
                      ),
                  ]),
                ),
                const SizedBox(height: 20),
              ],
              ResponsiveGrid(minWidth: 420, children: [
                SectionCard(
                  title: 'Announce at the gram sabha',
                  subtitle: 'Scholarship deadlines coming up. Families often miss these.',
                  child: soon.isEmpty
                      ? const Text('No scheme deadlines in the next 45 days.')
                      : Column(children: [for (final s in soon) _DeadlineTile(scheme: s)]),
                ),
                _RecentMissions(missions: d.missions, title: 'Your village tasks'),
              ]),
            ]);
          },
        ),
      ],
    );
  }
}

// ---------------------------------------------------------------- NGO

class _NgoData {
  _NgoData(this.missions, this.listings, this.schemes);

  final List<Mission> missions;
  final List<Listing> listings;
  final List<SchemeSummary> schemes;
}

class _NgoDashboard extends StatelessWidget {
  const _NgoDashboard();

  @override
  Widget build(BuildContext context) {
    final api = context.api;
    final session = context.session;
    return PageBody(
      title: 'Namaste, ${session.user!.name}',
      subtitle: 'Outreach in ${_districtOf(context)}: run camps to find every scholarship a student is owed, and open '
          'community missions and internships.',
      children: [
        Wrap(spacing: 12, runSpacing: 12, children: [
          FilledButton.icon(onPressed: () => context.go('/eligibility'), icon: const Icon(Icons.campaign), label: const Text('Start an outreach camp')),
          FilledButton.tonalIcon(onPressed: () => context.go('/missions/new'), icon: const Icon(Icons.add_task), label: const Text('Post a community mission')),
          OutlinedButton.icon(onPressed: () => context.go('/listings/new'), icon: const Icon(Icons.school_outlined), label: const Text('Post an internship')),
        ]),
        const SizedBox(height: 24),
        SectionCard(
          title: 'Today\'s camp',
          subtitle: 'Counted in this browser only. No student details are stored.',
          trailing: session.campScreened == 0 ? null : TextButton(onPressed: session.resetCamp, child: const Text('Reset')),
          child: Wrap(spacing: 16, runSpacing: 16, children: [
            StatCard(icon: Icons.person_search_outlined, label: 'Students screened', value: '${session.campScreened}'),
            StatCard(icon: Icons.check_circle_outline, label: 'Eligible schemes found', value: '${session.campEligible}', color: StatusColors.good),
            StatCard(icon: Icons.savings_outlined, label: 'Value unlocked', value: formatInr(session.campValueInr), hint: 'per year', color: StatusColors.good),
          ]),
        ),
        const SizedBox(height: 20),
        AsyncView<_NgoData>(
          load: () async => _NgoData(await api.partnerMissions(), await api.partnerListings(), await api.schemes()),
          builder: (context, d, _) {
            final applications = d.listings.fold<int>(0, (s, l) => s + (l.applications ?? 0));
            final soon = _closingSoon(d.schemes, 30);
            return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Wrap(spacing: 16, runSpacing: 16, children: [
                StatCard(icon: Icons.assignment_outlined, label: 'Community missions', value: '${d.missions.length}',
                    hint: '${d.missions.fold<int>(0, (s, m) => s + (m.approved ?? 0))} approved attempts'),
                StatCard(icon: Icons.school_outlined, label: 'Internships & openings', value: '${d.listings.length}', hint: plural(applications, 'application')),
                StatCard(icon: Icons.event_outlined, label: 'Schemes closing in 30 days', value: '${soon.length}',
                    color: soon.isEmpty ? StatusColors.neutral : StatusColors.warn),
              ]),
              const SizedBox(height: 20),
              ResponsiveGrid(minWidth: 420, children: [
                SectionCard(
                  title: 'Closing soon: plan your next camp',
                  child: soon.isEmpty
                      ? const Text('No scheme deadlines in the next 30 days.')
                      : Column(children: [for (final s in soon) _DeadlineTile(scheme: s)]),
                ),
                _RecentMissions(missions: d.missions, title: 'Community missions'),
              ]),
            ]);
          },
        ),
      ],
    );
  }
}

// ---------------------------------------------------------------- Employer

class _EmployerDashboard extends StatelessWidget {
  const _EmployerDashboard();

  @override
  Widget build(BuildContext context) {
    final api = context.api;
    return PageBody(
      title: 'Namaste, ${context.session.user!.name}',
      subtitle: 'Hiring in ${_districtOf(context)}: post apprenticeships and jobs, see who applies, and check skills with '
          'tamper-proof Proof of Skill credentials.',
      children: [
        Wrap(spacing: 12, runSpacing: 12, children: [
          FilledButton.icon(onPressed: () => context.go('/listings/new'), icon: const Icon(Icons.work_outline), label: const Text('Post an opening')),
          FilledButton.tonalIcon(onPressed: () => context.go('/verify'), icon: const Icon(Icons.verified_user_outlined), label: const Text('Verify a candidate')),
          OutlinedButton.icon(onPressed: () => context.go('/talent'), icon: const Icon(Icons.groups_2_outlined), label: const Text('Explore the talent pool')),
        ]),
        const SizedBox(height: 24),
        AsyncView<(List<Listing>, TalentPool)>(
          load: () async => (await api.partnerListings(), await api.talentPool()),
          builder: (context, d, _) {
            final (listings, pool) = d;
            final applications = listings.fold<int>(0, (s, l) => s + (l.applications ?? 0));
            final topSkills = pool.skills.where((s) => s.verified != null).take(5).toList();
            return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Wrap(spacing: 16, runSpacing: 16, children: [
                StatCard(icon: Icons.work_outline, label: 'Open positions', value: '${listings.where((l) => l.status == 'open').length}',
                    hint: '${listings.length} posted in total'),
                StatCard(icon: Icons.how_to_reg_outlined, label: 'Applications', value: '$applications', color: StatusColors.good),
                StatCard(icon: Icons.school_outlined, label: 'Students in district', value: '${pool.students}'),
                StatCard(icon: Icons.workspace_premium_outlined, label: 'With verified skills',
                    value: pool.verifiedStudents == null ? '<3' : '${pool.verifiedStudents}', hint: 'Proof of Skill holders'),
              ]),
              const SizedBox(height: 20),
              ResponsiveGrid(minWidth: 420, children: [
                SectionCard(
                  title: 'Top verified skills nearby',
                  trailing: TextButton(onPressed: () => context.go('/talent'), child: const Text('See all')),
                  child: topSkills.isEmpty
                      ? const Text('Verified skills appear here as teachers approve students\' Gaon Missions.')
                      : Column(children: [
                          for (final s in topSkills)
                            ListTile(
                              contentPadding: EdgeInsets.zero,
                              leading: const CircleAvatar(child: Icon(Icons.workspace_premium_outlined)),
                              title: Text(humanize(s.name)),
                              trailing: Text('${s.verified} verified', style: const TextStyle(fontWeight: FontWeight.w700)),
                            ),
                        ]),
                ),
                _RecentListings(listings: listings),
              ]),
            ]);
          },
        ),
      ],
    );
  }
}

// ---------------------------------------------------------------- District admin

class _AdminData {
  _AdminData(this.stats, this.pending, this.missions, this.listings);

  final DistrictStats stats;
  final int pending;
  final List<Mission> missions;
  final List<Listing> listings;
}

class _AdminDashboard extends StatelessWidget {
  const _AdminDashboard();

  @override
  Widget build(BuildContext context) {
    final api = context.api;
    final admin = context.session.can(Caps.districtStats);
    return PageBody(
      title: 'Namaste, ${context.session.user!.name}',
      subtitle: 'District overview for ${_districtOf(context)}: students, scholarships, missions, openings and money unlocked.',
      children: [
        Wrap(spacing: 12, runSpacing: 12, children: [
          FilledButton.icon(onPressed: () => context.go('/admin/review'), icon: const Icon(Icons.rule), label: const Text('Review data changes')),
          FilledButton.tonalIcon(onPressed: () => context.go('/admin/tools'), icon: const Icon(Icons.person_add_alt), label: const Text('Add a partner')),
          OutlinedButton.icon(onPressed: () => context.go('/talent'), icon: const Icon(Icons.groups_2_outlined), label: const Text('District talent pool')),
        ]),
        const SizedBox(height: 24),
        AsyncView<_AdminData>(
          load: () async => _AdminData(
            admin ? await api.adminStats() : DistrictStats(const {}),
            admin ? (await api.reviewQueue()).length : 0,
            await api.partnerMissions(),
            await api.partnerListings(),
          ),
          builder: (context, d, _) {
            final s = d.stats;
            return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Wrap(spacing: 16, runSpacing: 16, children: [
                StatCard(icon: Icons.school_outlined, label: 'Students onboarded', value: '${s['students_onboarded']}',
                    hint: '${s['profiles_built']} Kaabil Cards built'),
                StatCard(icon: Icons.savings_outlined, label: 'Scholarships found', value: '${s['scholarships_found']}',
                    hint: '${formatInr(s['scholarship_value_inr'])} a year', color: StatusColors.good),
                StatCard(icon: Icons.send_outlined, label: 'Applications', value: '${s['applications']}', hint: 'Schemes and openings'),
                StatCard(icon: Icons.assignment_turned_in_outlined, label: 'Missions approved', value: '${s['missions_approved']}',
                    hint: 'of ${s['missions_posted']} posted'),
                StatCard(icon: Icons.currency_rupee, label: 'Money unlocked', value: formatInr(s['money_unlocked_inr']),
                    hint: 'Scholarships + mission pay', color: StatusColors.good),
                InkWell(
                  borderRadius: BorderRadius.circular(16),
                  onTap: () => context.go('/admin/review'),
                  child: StatCard(icon: Icons.rule, label: 'Data changes to review', value: '${d.pending}',
                      hint: d.pending == 0 ? 'All caught up' : 'Open review queue →',
                      color: d.pending == 0 ? StatusColors.neutral : StatusColors.warn),
                ),
              ]),
              const SizedBox(height: 24),
              ResponsiveGrid(minWidth: 420, children: [
                _RecentMissions(missions: d.missions, title: 'Missions (all partners)'),
                _RecentListings(listings: d.listings, title: 'Openings (all partners)'),
              ]),
            ]);
          },
        ),
      ],
    );
  }
}

// ---------------------------------------------------------------- shared pieces

List<SchemeSummary> _closingSoon(List<SchemeSummary> schemes, int days) {
  final soon = schemes.where((s) {
    final d = daysUntil(s.deadline);
    return d != null && d >= 0 && d <= days;
  }).toList();
  soon.sort((a, b) => a.deadline!.compareTo(b.deadline!));
  return soon;
}

class _DeadlineTile extends StatelessWidget {
  const _DeadlineTile({required this.scheme});

  final SchemeSummary scheme;

  @override
  Widget build(BuildContext context) {
    final days = daysUntil(scheme.deadline) ?? 0;
    return ListTile(
      contentPadding: EdgeInsets.zero,
      leading: CircleAvatar(
        backgroundColor: (days <= 7 ? StatusColors.bad : StatusColors.warn).withValues(alpha: 0.15),
        child: Text('$days', style: TextStyle(fontWeight: FontWeight.w800, color: days <= 7 ? StatusColors.bad : StatusColors.warn)),
      ),
      title: Text(scheme.name, maxLines: 1, overflow: TextOverflow.ellipsis),
      subtitle: Text('${formatInr(scheme.benefitInr)} · last date ${formatDate(scheme.deadline)}'
          '${scheme.documents.isEmpty ? '' : ' · bring ${scheme.documents.take(2).map(humanize).join(', ')}'}'),
    );
  }
}

class _RecentMissions extends StatelessWidget {
  const _RecentMissions({required this.missions, required this.title});

  final List<Mission> missions;
  final String title;

  @override
  Widget build(BuildContext context) {
    return SectionCard(
      title: title,
      trailing: TextButton(onPressed: () => context.go('/missions'), child: const Text('See all')),
      child: missions.isEmpty
          ? const Text('Nothing posted yet.')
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
    );
  }
}

class _RecentListings extends StatelessWidget {
  const _RecentListings({required this.listings, this.title = 'Your openings'});

  final List<Listing> listings;
  final String title;

  @override
  Widget build(BuildContext context) {
    return SectionCard(
      title: title,
      trailing: TextButton(onPressed: () => context.go('/listings'), child: const Text('See all')),
      child: listings.isEmpty
          ? const Text('No openings yet.')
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
    );
  }
}

IconData listingIcon(String type) => switch (type) {
      'apprenticeship' => Icons.handyman_outlined,
      'internship' => Icons.school_outlined,
      _ => Icons.work_outline,
    };
