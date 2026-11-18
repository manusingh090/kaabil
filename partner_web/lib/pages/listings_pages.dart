// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:go_router/go_router.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../app/session.dart';
import '../ui/rule_builder.dart';
import '../ui/widgets.dart';
import 'dashboard_page.dart' show listingIcon;

const _types = [
  ('apprenticeship', 'Apprenticeship', 'Learn on the job with a stipend'),
  ('internship', 'Internship', 'Short placement, often during holidays'),
  ('job', 'Job', 'Paid work for students who have finished school'),
];

// ---------------------------------------------------------------- list

class ListingsPage extends StatefulWidget {
  const ListingsPage({super.key});

  @override
  State<ListingsPage> createState() => _ListingsPageState();
}

class _ListingsPageState extends State<ListingsPage> {
  String _type = 'all';

  @override
  Widget build(BuildContext context) {
    return PageBody(
      title: 'Openings',
      subtitle: 'Apprenticeships, internships and jobs for students. Students see whether they qualify, and you see '
          'who applied.',
      actions: [FilledButton.icon(onPressed: () => context.go('/listings/new'), icon: const Icon(Icons.add), label: const Text('New opening'))],
      children: [
        AsyncView<List<Listing>>(
          load: context.api.partnerListings,
          builder: (context, listings, reload) {
            if (listings.isEmpty) {
              return EmptyState(
                icon: Icons.work_outline,
                title: 'No openings yet',
                message: 'Example: "Tailoring apprentice, ₹6,000 a month, for students in Class 10 to 12".',
                action: FilledButton(onPressed: () => context.go('/listings/new'), child: const Text('Post your first opening')),
              );
            }
            final shown = listings.where((l) => _type == 'all' || l.type == _type).toList();
            return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Row(children: [
                Flexible(
                  child: SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: SegmentedButton<String>(
                      segments: [
                        const ButtonSegment(value: 'all', label: Text('All')),
                        for (final (value, label, _) in _types) ButtonSegment(value: value, label: Text(label)),
                      ],
                      selected: {_type},
                      onSelectionChanged: (s) => setState(() => _type = s.first),
                    ),
                  ),
                ),
                IconButton(tooltip: 'Refresh', onPressed: reload, icon: const Icon(Icons.refresh)),
              ]),
              const SizedBox(height: 16),
              ResponsiveGrid(minWidth: 360, children: [for (final l in shown) _ListingCard(listing: l)]),
            ]);
          },
        ),
      ],
    );
  }
}

class _ListingCard extends StatelessWidget {
  const _ListingCard({required this.listing});

  final Listing listing;

  @override
  Widget build(BuildContext context) {
    final l = listing;
    final scheme = Theme.of(context).colorScheme;
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => context.go('/listings/${l.id}'),
        child: Padding(
          padding: const EdgeInsets.all(18),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              CircleAvatar(child: Icon(listingIcon(l.type))),
              const SizedBox(width: 12),
              Expanded(child: Text(humanize(l.type), style: TextStyle(color: scheme.onSurfaceVariant))),
              StatusChip.forStatus(l.status),
            ]),
            const SizedBox(height: 12),
            Text(l.title, maxLines: 2, overflow: TextOverflow.ellipsis,
                style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600)),
            const SizedBox(height: 6),
            Text('${l.district} · ${l.stipendInr == null ? 'No stipend' : '${formatInr(l.stipendInr)} a month'}',
                style: TextStyle(color: scheme.onSurfaceVariant, fontSize: 13)),
            const SizedBox(height: 10),
            Text('Who can apply: ${describeRule(l.rule)}', maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 13)),
            const SizedBox(height: 12),
            Row(children: [
              Icon(Icons.how_to_reg_outlined, size: 18, color: scheme.primary),
              const SizedBox(width: 6),
              Text(plural(l.applications ?? 0, 'application'), style: const TextStyle(fontWeight: FontWeight.w600)),
            ]),
          ]),
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------- new listing

class NewListingPage extends StatefulWidget {
  const NewListingPage({super.key});

  @override
  State<NewListingPage> createState() => _NewListingPageState();
}

class _NewListingPageState extends State<NewListingPage> {
  final _form = GlobalKey<FormState>();
  final _title = TextEditingController();
  final _description = TextEditingController();
  late final _district = TextEditingController(text: context.session.user?.district ?? '');
  final _stipend = TextEditingController();
  final _source = TextEditingController();
  String _type = 'apprenticeship';
  Json? _rule;
  bool _saving = false;

  @override
  void dispose() {
    for (final c in [_title, _description, _district, _stipend, _source]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_form.currentState!.validate()) return;
    setState(() => _saving = true);
    try {
      final listing = await context.api.createListing(ListingDraft(
        type: _type,
        title: _title.text.trim(),
        description: _description.text.trim(),
        district: _district.text.trim(),
        stipendInr: int.tryParse(_stipend.text),
        rule: _rule,
        sourceUrl: _source.text.trim(),
      ));
      if (!mounted) return;
      showSnack(context, 'Opening posted.');
      context.go('/listings/${listing.id}');
    } on ApiException catch (e) {
      if (mounted) showSnack(context, e.message, error: true);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return PageBody(
      title: 'New opening',
      subtitle: 'Students in the district see it in the Kaabil app, with a clear "you qualify" or "answer one question" message.',
      children: [
        Form(
          key: _form,
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            SectionCard(
              title: 'What kind of opening?',
              child: Wrap(spacing: 12, runSpacing: 12, children: [
                for (final (value, label, hint) in _types)
                  SizedBox(
                    width: 250,
                    child: _ChoiceCard(
                      selected: _type == value,
                      icon: listingIcon(value),
                      title: label,
                      subtitle: hint,
                      onTap: () => setState(() => _type = value),
                    ),
                  ),
              ]),
            ),
            const SizedBox(height: 20),
            SectionCard(
              title: 'Details',
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                TextFormField(
                  controller: _title,
                  decoration: const InputDecoration(labelText: 'Title', hintText: 'Tailoring apprentice at Bharat Textiles'),
                  validator: (v) => (v ?? '').trim().length < 3 ? 'Give the opening a title' : null,
                ),
                const SizedBox(height: 16),
                TextFormField(
                  controller: _description,
                  maxLines: 3,
                  decoration: const InputDecoration(labelText: 'What will the student do and learn?'),
                ),
                const SizedBox(height: 16),
                Wrap(spacing: 16, runSpacing: 16, children: [
                  SizedBox(
                    width: 240,
                    child: TextFormField(
                      controller: _district,
                      decoration: const InputDecoration(labelText: 'District', prefixIcon: Icon(Icons.place_outlined)),
                      validator: (v) => (v ?? '').trim().isEmpty ? 'Required' : null,
                    ),
                  ),
                  SizedBox(
                    width: 220,
                    child: TextFormField(
                      controller: _stipend,
                      keyboardType: TextInputType.number,
                      inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                      decoration: const InputDecoration(labelText: 'Stipend (optional)', prefixText: '₹ ', suffixText: 'a month'),
                    ),
                  ),
                  SizedBox(
                    width: 420,
                    child: TextFormField(
                      controller: _source,
                      decoration: const InputDecoration(labelText: 'Official link (optional)', hintText: 'https://apprenticeshipindia.gov.in/...'),
                    ),
                  ),
                ]),
              ]),
            ),
            const SizedBox(height: 20),
            SectionCard(
              title: 'Who can apply?',
              subtitle: 'Optional. Kaabil checks this rule for each student, the same way it checks scholarships.',
              child: RuleBuilder(onChanged: (r) => _rule = r),
            ),
            const SizedBox(height: 20),
            Row(children: [
              FilledButton.icon(
                onPressed: _saving ? null : _submit,
                icon: _saving ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.send),
                label: const Text('Post opening'),
              ),
              const SizedBox(width: 12),
              TextButton(onPressed: () => context.go('/listings'), child: const Text('Cancel')),
            ]),
          ]),
        ),
      ],
    );
  }
}

class _ChoiceCard extends StatelessWidget {
  const _ChoiceCard({required this.selected, required this.icon, required this.title, required this.subtitle, required this.onTap});

  final bool selected;
  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(14),
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(14),
          color: selected ? scheme.primaryContainer : null,
          border: Border.all(color: selected ? scheme.primary : scheme.outlineVariant, width: selected ? 2 : 1),
        ),
        child: Row(children: [
          Icon(icon, color: selected ? scheme.primary : scheme.onSurfaceVariant),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(title, style: const TextStyle(fontWeight: FontWeight.w700)),
              Text(subtitle, style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant)),
            ]),
          ),
          if (selected) Icon(Icons.check_circle, color: scheme.primary),
        ]),
      ),
    );
  }
}

// ---------------------------------------------------------------- detail

class ListingDetailPage extends StatelessWidget {
  const ListingDetailPage({super.key, required this.id});

  final String id;

  @override
  Widget build(BuildContext context) {
    final api = context.api;
    return AsyncView<(Listing, List<Application>)>(
      load: () async => (await api.listing(id), await api.listingApplications(id)),
      builder: (context, data, reload) {
        final (l, apps) = data;
        return PageBody(
          title: l.title,
          subtitle: l.description.isEmpty ? null : l.description,
          actions: [
            OutlinedButton.icon(onPressed: () => context.go('/listings'), icon: const Icon(Icons.arrow_back), label: const Text('All openings')),
            if (l.sourceUrl.isNotEmpty)
              OutlinedButton.icon(onPressed: () => openLink(l.sourceUrl), icon: const Icon(Icons.open_in_new), label: const Text('Official link')),
            IconButton(tooltip: 'Refresh', onPressed: reload, icon: const Icon(Icons.refresh)),
          ],
          children: [
            Card(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: Wrap(spacing: 24, runSpacing: 16, children: [
                  InfoTile(icon: listingIcon(l.type), label: 'Type', value: humanize(l.type)),
                  InfoTile(icon: Icons.place_outlined, label: 'District', value: l.district),
                  InfoTile(icon: Icons.currency_rupee, label: 'Stipend', value: l.stipendInr == null ? 'None' : '${formatInr(l.stipendInr)} a month'),
                  InfoTile(icon: Icons.event_outlined, label: 'Posted', value: formatDate(l.createdAt?.toLocal())),
                  InfoTile(icon: Icons.how_to_reg_outlined, label: 'Applications', value: '${apps.length}'),
                ]),
              ),
            ),
            const SizedBox(height: 20),
            SectionCard(title: 'Who can apply', child: Text(describeRule(l.rule))),
            const SizedBox(height: 20),
            SectionCard(
              title: 'Applications',
              subtitle: 'Applicants are shown by reference only. The student\'s teacher shares contact details with consent.',
              child: apps.isEmpty
                  ? const Text('No applications yet.')
                  : Column(children: [
                      for (final a in apps)
                        ListTile(
                          contentPadding: EdgeInsets.zero,
                          leading: const CircleAvatar(child: Icon(Icons.person_outline)),
                          title: Text(shortId(a.userId)),
                          subtitle: Text('Applied ${formatDate(a.createdAt?.toLocal())}'),
                          trailing: StatusChip.forStatus(a.status),
                        ),
                    ]),
            ),
          ],
        );
      },
    );
  }
}
