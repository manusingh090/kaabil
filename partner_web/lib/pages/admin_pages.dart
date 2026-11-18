import 'dart:convert';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../app/session.dart';
import '../app/theme.dart';
import '../ui/widgets.dart';

// ---------------------------------------------------------------- review queue

class ReviewQueuePage extends StatefulWidget {
  const ReviewQueuePage({super.key});

  @override
  State<ReviewQueuePage> createState() => _ReviewQueuePageState();
}

class _ReviewQueuePageState extends State<ReviewQueuePage> {
  String _status = 'pending';
  int _version = 0;

  Future<void> _decide(ChangeRequest r, bool approve) async {
    final note = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(approve ? 'Approve this change?' : 'Reject this change?'),
        content: SizedBox(
          width: 420,
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(approve
                ? 'Students will see the new ${humanize(r.targetTable).toLowerCase()} data straight away (next content pack on phones).'
                : 'The person who suggested it will see your note.'),
            const SizedBox(height: 12),
            TextField(controller: note, decoration: const InputDecoration(labelText: 'Note (optional)')),
          ]),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: Text(approve ? 'Approve' : 'Reject')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    try {
      await context.api.review(r.id, approve: approve, note: note.text.trim());
      if (!mounted) return;
      showSnack(context, approve ? 'Approved and applied.' : 'Rejected.');
      setState(() => _version++);
    } on ApiException catch (e) {
      if (mounted) showSnack(context, e.message, error: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    return PageBody(
      title: 'Review queue',
      subtitle: 'Data changes suggested by partners and teachers. Check each one against its official source before approving.',
      children: [
        Row(children: [
          SegmentedButton<String>(
            segments: const [
              ButtonSegment(value: 'pending', label: Text('Pending'), icon: Icon(Icons.schedule)),
              ButtonSegment(value: 'approved', label: Text('Approved'), icon: Icon(Icons.check)),
              ButtonSegment(value: 'rejected', label: Text('Rejected'), icon: Icon(Icons.close)),
            ],
            selected: {_status},
            onSelectionChanged: (s) => setState(() => _status = s.first),
          ),
        ]),
        const SizedBox(height: 16),
        AsyncView<List<ChangeRequest>>(
          key: ValueKey('$_status-$_version'),
          load: () => context.api.reviewQueue(status: _status),
          builder: (context, items, reload) {
            if (items.isEmpty) {
              return EmptyState(
                icon: Icons.inbox_outlined,
                title: _status == 'pending' ? 'Nothing to review' : 'No $_status changes',
                message: _status == 'pending' ? 'New suggestions from partners and teachers appear here.' : 'Reviewed changes are kept for the record.',
              );
            }
            return Column(children: [
              for (final r in items)
                Padding(
                  padding: const EdgeInsets.only(bottom: 16),
                  child: SectionCard(
                    title: '${humanize(r.targetTable)} · ${r.targetId}',
                    subtitle: 'Suggested ${formatDate(r.createdAt?.toLocal())}${r.reason.isEmpty ? '' : ' · "${r.reason}"'}',
                    trailing: StatusChip.forStatus(r.status),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                      Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: Theme.of(context).colorScheme.surfaceContainerHighest.withValues(alpha: 0.5),
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: SelectableText(const JsonEncoder.withIndent('  ').convert(r.payload),
                            style: const TextStyle(fontFamily: 'monospace', fontSize: 13)),
                      ),
                      if (r.reviewNote.isNotEmpty) ...[const SizedBox(height: 8), Text('Review note: ${r.reviewNote}')],
                      if (r.status == 'pending') ...[
                        const SizedBox(height: 12),
                        Wrap(spacing: 12, children: [
                          FilledButton.icon(onPressed: () => _decide(r, true), icon: const Icon(Icons.check), label: const Text('Approve')),
                          OutlinedButton.icon(onPressed: () => _decide(r, false), icon: const Icon(Icons.close), label: const Text('Reject')),
                        ]),
                      ],
                    ]),
                  ),
                ),
            ]);
          },
        ),
      ],
    );
  }
}

// ---------------------------------------------------------------- admin tools

class AdminToolsPage extends StatelessWidget {
  const AdminToolsPage({super.key});

  @override
  Widget build(BuildContext context) {
    return const PageBody(
      title: 'Admin tools',
      subtitle: 'Create partner accounts, add schools, and send scholarship deadline reminders.',
      children: [
        ResponsiveGrid(minWidth: 460, children: [_CreateAccountCard(), _AddSchoolCard()]),
        SizedBox(height: 16),
        _RemindersCard(),
      ],
    );
  }
}

class _CreateAccountCard extends StatefulWidget {
  const _CreateAccountCard();

  @override
  State<_CreateAccountCard> createState() => _CreateAccountCardState();
}

class _CreateAccountCardState extends State<_CreateAccountCard> {
  String _role = 'partner';
  String _partnerType = 'panchayat';
  final _name = TextEditingController();
  final _phone = TextEditingController();
  late final _district = TextEditingController(text: context.session.user?.district ?? '');
  bool _busy = false;

  @override
  void dispose() {
    for (final c in [_name, _phone, _district]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _create() async {
    setState(() => _busy = true);
    try {
      final user = await context.api.createAccount(
        role: _role,
        partnerType: _role == 'partner' ? _partnerType : null,
        phone: _phone.text.trim(),
        name: _name.text.trim(),
        district: _district.text.trim(),
      );
      if (!mounted) return;
      showSnack(context, '${user.name} (${user.kindLabel}) can now sign in with ${_phone.text.trim()}.');
      _name.clear();
      _phone.clear();
    } on ApiException catch (e) {
      if (mounted) showSnack(context, e.message, error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return SectionCard(
      title: 'Create an account',
      subtitle: 'Partners (panchayat, NGO, employer), teachers or other admins. Students sign up in the app.',
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        SegmentedButton<String>(
          segments: const [
            ButtonSegment(value: 'partner', label: Text('Partner')),
            ButtonSegment(value: 'teacher', label: Text('Teacher')),
            ButtonSegment(value: 'admin', label: Text('Admin')),
          ],
          selected: {_role},
          onSelectionChanged: (s) => setState(() => _role = s.first),
        ),
        if (_role == 'partner') ...[
          const SizedBox(height: 12),
          Text('What kind of organisation?', style: Theme.of(context).textTheme.labelLarge),
          const SizedBox(height: 6),
          SegmentedButton<String>(
            segments: const [
              ButtonSegment(value: 'panchayat', label: Text('Panchayat'), icon: Icon(Icons.account_balance_outlined)),
              ButtonSegment(value: 'ngo', label: Text('NGO'), icon: Icon(Icons.volunteer_activism_outlined)),
              ButtonSegment(value: 'employer', label: Text('Employer'), icon: Icon(Icons.factory_outlined)),
            ],
            selected: {_partnerType},
            onSelectionChanged: (s) => setState(() => _partnerType = s.first),
          ),
          const SizedBox(height: 6),
          Text(
            switch (_partnerType) {
              'panchayat' => 'Posts village tasks and helps families with schemes.',
              'ngo' => 'Runs outreach camps, community missions and internships.',
              _ => 'Posts openings, sees the talent pool and verifies candidates.',
            },
            style: TextStyle(fontSize: 12, color: Theme.of(context).colorScheme.onSurfaceVariant),
          ),
        ],
        const SizedBox(height: 16),
        TextField(controller: _name, decoration: const InputDecoration(labelText: 'Name', hintText: 'Gram Panchayat Velhe')),
        const SizedBox(height: 12),
        TextField(controller: _phone, keyboardType: TextInputType.phone, decoration: const InputDecoration(labelText: 'Mobile number', prefixText: '+91  ')),
        const SizedBox(height: 12),
        TextField(controller: _district, decoration: const InputDecoration(labelText: 'District')),
        const SizedBox(height: 16),
        Align(
          alignment: Alignment.centerLeft,
          child: FilledButton.icon(onPressed: _busy ? null : _create, icon: const Icon(Icons.person_add_alt), label: const Text('Create account')),
        ),
      ]),
    );
  }
}

class _AddSchoolCard extends StatefulWidget {
  const _AddSchoolCard();

  @override
  State<_AddSchoolCard> createState() => _AddSchoolCardState();
}

class _AddSchoolCardState extends State<_AddSchoolCard> {
  final _name = TextEditingController();
  late final _district = TextEditingController(text: context.session.user?.district ?? '');
  final _udise = TextEditingController();
  bool _busy = false;

  @override
  void dispose() {
    for (final c in [_name, _district, _udise]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _add() async {
    setState(() => _busy = true);
    try {
      final school = await context.api.createSchool(
          name: _name.text.trim(), district: _district.text.trim(), udiseCode: _udise.text.trim().isEmpty ? null : _udise.text.trim());
      if (!mounted) return;
      showSnack(context, '${school.name} added. Teachers can now pick it in the app.');
      _name.clear();
      _udise.clear();
    } on ApiException catch (e) {
      if (mounted) showSnack(context, e.message, error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return SectionCard(
      title: 'Add a school',
      subtitle: 'Teachers link their classes to a school; the district dashboard groups results by school.',
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        TextField(controller: _name, decoration: const InputDecoration(labelText: 'School name', hintText: 'ZP School Velhe')),
        const SizedBox(height: 12),
        TextField(controller: _district, decoration: const InputDecoration(labelText: 'District')),
        const SizedBox(height: 12),
        TextField(controller: _udise, decoration: const InputDecoration(labelText: 'UDISE code (optional)')),
        const SizedBox(height: 16),
        Align(
          alignment: Alignment.centerLeft,
          child: FilledButton.icon(onPressed: _busy ? null : _add, icon: const Icon(Icons.add_business_outlined), label: const Text('Add school')),
        ),
      ]),
    );
  }
}

class _RemindersCard extends StatefulWidget {
  const _RemindersCard();

  @override
  State<_RemindersCard> createState() => _RemindersCardState();
}

class _RemindersCardState extends State<_RemindersCard> {
  double _days = 7;
  ReminderRun? _last;
  bool _busy = false;

  Future<void> _run() async {
    setState(() => _busy = true);
    try {
      final run = await context.api.runReminders(daysAhead: _days.round());
      setState(() => _last = run);
    } on ApiException catch (e) {
      if (mounted) showSnack(context, e.message, error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return SectionCard(
      title: 'Scholarship deadline reminders',
      subtitle: 'Texts every student who is eligible (or one answer away) for a scheme closing soon and has not applied yet.',
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Row(children: [
          const Text('Deadlines within'),
          Expanded(
            child: Slider(value: _days, min: 1, max: 30, divisions: 29, label: '${_days.round()} days', onChanged: (v) => setState(() => _days = v)),
          ),
          SizedBox(width: 70, child: Text('${_days.round()} days', style: const TextStyle(fontWeight: FontWeight.w700))),
        ]),
        const SizedBox(height: 8),
        Wrap(spacing: 16, runSpacing: 12, crossAxisAlignment: WrapCrossAlignment.center, children: [
          FilledButton.icon(onPressed: _busy ? null : _run, icon: const Icon(Icons.sms_outlined), label: const Text('Send reminders now')),
          if (_last != null) ...[
            StatusChip('Sent ${_last!.sent}', color: StatusColors.good, icon: Icons.check),
            StatusChip('Skipped ${_last!.skipped}', color: StatusColors.neutral),
          ],
        ]),
      ]),
    );
  }
}
