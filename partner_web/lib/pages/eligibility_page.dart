// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../app/session.dart';
import '../app/theme.dart';
import '../ui/widgets.dart';

/// Haq engine for NGOs and panchayat staff: check a student's scheme eligibility during outreach.
class EligibilityPage extends StatefulWidget {
  const EligibilityPage({super.key});

  @override
  State<EligibilityPage> createState() => _EligibilityPageState();
}

class _EligibilityPageState extends State<EligibilityPage> {
  int? _class;
  String? _schoolType;
  String? _gender;
  String? _category;
  bool? _nmmsPassed;
  final _income = TextEditingController();
  List<SchemeResult>? _results;
  bool _busy = false;
  String? _error;
  int _formVersion = 0;

  void _nextStudent({required bool save}) {
    final results = _results;
    final session = context.session;
    if (save && results != null) {
      final eligible = results.where((r) => r.result == 'eligible').toList();
      session.addToCamp(eligible: eligible.length, valueInr: eligible.fold<int>(0, (s, r) => s + r.benefitInr));
    }
    setState(() {
      _class = null;
      _schoolType = _gender = _category = null;
      _nmmsPassed = null;
      _income.clear();
      _results = null;
      _error = null;
      _formVersion++;
    });
    if (save) showSnack(context, "Saved to today's camp. Ready for the next student.");
  }

  @override
  void dispose() {
    _income.dispose();
    super.dispose();
  }

  Json get _facts => {
        if (_class != null) 'class': _class,
        if (_schoolType != null) 'school_type': _schoolType,
        if (_gender != null) 'gender': _gender,
        if (_category != null) 'category': _category,
        if (_nmmsPassed != null) 'nmms_exam_passed': _nmmsPassed,
        if (int.tryParse(_income.text) != null) 'family_income': int.parse(_income.text),
      };

  Future<void> _check() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final results = await context.api.checkEligibility(_facts);
      setState(() => _results = results);
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _answer(String fact) {
    // Jump-start the one question Kaabil asks for a "maybe".
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text('Ask the student: ${humanize(fact)}?'),
        content: const Text('Fill in this answer on the form, then check again. One answer can turn a "maybe" into "eligible".'),
        actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('OK'))],
      ),
    );
  }

  Widget _dropdown<T>(String label, T? value, Map<T, String> options, ValueChanged<T?> onChanged, {String? helper}) {
    return SizedBox(
      width: 230,
      child: DropdownButtonFormField<T?>(
        key: ValueKey('$label-$_formVersion'),
        initialValue: value,
        isExpanded: true,
        decoration: InputDecoration(labelText: label, helperText: helper, helperMaxLines: 2),
        items: [
          const DropdownMenuItem(value: null, child: Text('Not known')),
          for (final e in options.entries) DropdownMenuItem(value: e.key, child: Text(e.value)),
        ],
        onChanged: onChanged,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final results = _results;
    final session = context.session;
    final camp = session.can(Caps.outreachCamp);
    final (title, subtitle) = switch (session.user?.partnerType) {
      'ngo' => ('Outreach camp', 'Screen students one after another at a camp. For each, see every scholarship they '
          'qualify for, the one question that settles a "maybe", and the documents to bring.'),
      'panchayat' => ('Scheme help for families', 'When a family visits the panchayat office, check which scholarships '
          'their child can get and which documents to collect.'),
      _ => ('Scheme checker', 'Check which scholarships and schemes a student qualifies for. Rules decide, not AI: every '
          'answer shows its reasons and the official source.'),
    };
    return PageBody(
      title: title,
      subtitle: subtitle,
      children: [
        if (camp) ...[
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Wrap(spacing: 24, runSpacing: 12, crossAxisAlignment: WrapCrossAlignment.center, children: [
                const Icon(Icons.campaign, color: StatusColors.good),
                Text("Today's camp", style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                Text('${session.campScreened} screened'),
                Text('${session.campEligible} eligible schemes found'),
                Text('${formatInr(session.campValueInr)} a year unlocked',
                    style: const TextStyle(fontWeight: FontWeight.w700, color: StatusColors.good)),
                if (session.campScreened > 0) TextButton(onPressed: session.resetCamp, child: const Text('Start a new camp')),
              ]),
            ),
          ),
          const SizedBox(height: 16),
        ],
        const InfoBanner('Use this during outreach. Nothing you enter here is saved. Ask about caste category or income '
            'only with the student\'s and guardian\'s consent.', icon: Icons.privacy_tip_outlined),
        const SizedBox(height: 20),
        SectionCard(
          title: 'About the student',
          subtitle: 'Leave anything you don\'t know. Kaabil will say "maybe" and tell you the one question to ask.',
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Wrap(spacing: 16, runSpacing: 16, children: [
              _dropdown<int>('Class', _class, {for (var c = 6; c <= 12; c++) c: 'Class $c'}, (v) => setState(() => _class = v)),
              _dropdown<String>('School type', _schoolType,
                  {'government': 'Government', 'aided': 'Aided', 'local_body': 'Local body', 'private': 'Private'},
                  (v) => setState(() => _schoolType = v)),
              _dropdown<String>('Gender', _gender, {'female': 'Female', 'male': 'Male', 'other': 'Other'}, (v) => setState(() => _gender = v)),
              SizedBox(
                width: 230,
                child: TextField(
                  controller: _income,
                  keyboardType: TextInputType.number,
                  inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                  decoration: const InputDecoration(labelText: 'Family income', prefixText: '₹ ', suffixText: 'a year'),
                ),
              ),
              _dropdown<String>('Category', _category, {'GEN': 'General', 'OBC': 'OBC', 'SC': 'SC', 'ST': 'ST', 'EWS': 'EWS'},
                  (v) => setState(() => _category = v), helper: 'Only with consent'),
              _dropdown<bool>('Passed NMMS exam?', _nmmsPassed, {true: 'Yes', false: 'No'}, (v) => setState(() => _nmmsPassed = v)),
            ]),
            const SizedBox(height: 20),
            Row(children: [
              FilledButton.icon(
                onPressed: _busy ? null : _check,
                icon: _busy ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.fact_check),
                label: const Text('Check eligibility'),
              ),
            ]),
          ]),
        ),
        const SizedBox(height: 20),
        if (_error != null) ErrorPanel(message: _error!),
        if (results != null) ...[
          Wrap(spacing: 10, runSpacing: 10, children: [
            _CountChip('Eligible', results.where((r) => r.result == 'eligible').length, StatusColors.good),
            _CountChip('Maybe', results.where((r) => r.result == 'maybe').length, StatusColors.warn),
            _CountChip('Not eligible', results.where((r) => r.result == 'no').length, StatusColors.neutral),
            _CountChip('Total value', results.where((r) => r.result == 'eligible').fold<int>(0, (s, r) => s + r.benefitInr),
                StatusColors.good, money: true),
          ]),
          if (camp) ...[
            const SizedBox(height: 12),
            Wrap(spacing: 12, runSpacing: 8, children: [
              FilledButton.icon(
                onPressed: () => _nextStudent(save: true),
                icon: const Icon(Icons.person_add_alt_1),
                label: const Text('Save to camp & next student'),
              ),
              TextButton(onPressed: () => _nextStudent(save: false), child: const Text('Skip without saving')),
            ]),
          ],
          const SizedBox(height: 16),
          if (results.isEmpty) const Text('No schemes loaded on the server yet.'),
          ResponsiveGrid(minWidth: 420, children: [for (final r in results) _SchemeResultCard(result: r, onAsk: _answer)]),
        ],
      ],
    );
  }
}

class _CountChip extends StatelessWidget {
  const _CountChip(this.label, this.count, this.color, {this.money = false});

  final String label;
  final int count;
  final Color color;
  final bool money;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
        decoration: BoxDecoration(color: color.withValues(alpha: 0.12), borderRadius: BorderRadius.circular(12)),
        child: Text('$label: ${money ? formatInr(count) : count}', style: TextStyle(color: color, fontWeight: FontWeight.w700)),
      );
}

class _SchemeResultCard extends StatelessWidget {
  const _SchemeResultCard({required this.result, required this.onAsk});

  final SchemeResult result;
  final ValueChanged<String> onAsk;

  @override
  Widget build(BuildContext context) {
    final r = result;
    final scheme = Theme.of(context).colorScheme;
    final days = daysUntil(r.deadline);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Expanded(child: Text(r.name, style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700))),
            const SizedBox(width: 8),
            StatusChip.forStatus(r.result),
          ]),
          const SizedBox(height: 6),
          Text('${formatInr(r.benefitInr)} benefit'
              '${r.deadline == null ? '' : ' · apply by ${formatDate(r.deadline)}${days != null && days >= 0 ? ' ($days days left)' : ''}'}',
              style: TextStyle(color: scheme.onSurfaceVariant)),
          if (r.result == 'maybe' && r.askFact != null) ...[
            const SizedBox(height: 12),
            Material(
              color: StatusColors.warn.withValues(alpha: 0.1),
              borderRadius: BorderRadius.circular(10),
              child: ListTile(
                dense: true,
                leading: const Icon(Icons.record_voice_over_outlined, color: StatusColors.warn),
                title: Text('Ask: ${humanize(r.askFact!)}', style: const TextStyle(fontWeight: FontWeight.w700)),
                subtitle: const Text('This one answer decides it'),
                onTap: () => onAsk(r.askFact!),
              ),
            ),
          ],
          const SizedBox(height: 12),
          for (final reason in r.reasons)
            Padding(
              padding: const EdgeInsets.only(bottom: 4),
              child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Icon(
                  switch (reason.result) { 'true' => Icons.check_circle, 'false' => Icons.cancel, _ => Icons.help_outline },
                  size: 18,
                  color: switch (reason.result) { 'true' => StatusColors.good, 'false' => StatusColors.bad, _ => StatusColors.warn },
                ),
                const SizedBox(width: 8),
                Expanded(child: Text(humanize(reason.text))),
              ]),
            ),
          if (r.documents.isNotEmpty) ...[
            const SizedBox(height: 10),
            Text('Documents needed', style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant)),
            const SizedBox(height: 6),
            Wrap(spacing: 6, runSpacing: 6, children: [
              for (final d in r.documents) Chip(label: Text(humanize(d)), visualDensity: VisualDensity.compact),
            ]),
          ],
          const SizedBox(height: 12),
          Wrap(spacing: 8, children: [
            if (r.sourceUrl.isNotEmpty)
              TextButton.icon(onPressed: () => openLink(r.sourceUrl), icon: const Icon(Icons.description_outlined), label: const Text('Official notice')),
            if (r.applyUrl.isNotEmpty && r.result != 'no')
              TextButton.icon(onPressed: () => openLink(r.applyUrl), icon: const Icon(Icons.open_in_new), label: const Text('Apply portal')),
          ]),
        ]),
      ),
    );
  }
}
