import 'dart:convert';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../app/session.dart';
import '../app/theme.dart';
import '../ui/widgets.dart';

const _tables = {
  'schemes': ('Scholarship / scheme', 'nmmss', {
    'name': 'National Means-cum-Merit Scholarship',
    'benefit_inr': 12000,
    'deadline': '2026-12-31',
    'source_url': 'https://scholarships.gov.in/...',
    'last_checked': '2026-11-07',
  }),
  'careers': ('Career', 'textile_designer', {
    'title_en': 'Textile designer',
    'title_hi': 'टेक्सटाइल डिज़ाइनर',
    'train_months': 12,
    'train_cost_inr': 30000,
    'entry_wage_month_inr': 12000,
    'wage_5y_month_inr': 35000,
    'demand_tag': 'high',
    'source_url': 'https://...',
  }),
  'courses': ('Course', 'swayam_textile_101', {
    'provider': 'SWAYAM',
    'title': 'Basics of textile design',
    'url': 'https://swayam.gov.in/...',
    'hours': 6,
    'skill_ids': ['design'],
  }),
  'exams': ('Exam', 'nift_2027', {'name': 'NIFT entrance', 'career_ids': ['textile_designer'], 'apply_by': '2027-01-10', 'url': 'https://...'}),
  'skills': ('Skill', 'stitching', {'name_en': 'stitching', 'name_hi': 'सिलाई', 'name_mr': 'शिवणकाम', 'synonyms': ['silai']}),
};

/// Anyone (partner, admin) proposes a correction; a district admin reviews it before students see it.
class DataChangePage extends StatefulWidget {
  const DataChangePage({super.key});

  @override
  State<DataChangePage> createState() => _DataChangePageState();
}

class _DataChangePageState extends State<DataChangePage> {
  String _table = 'schemes';
  final _id = TextEditingController();
  final _payload = TextEditingController();
  final _reason = TextEditingController();
  String? _jsonError;
  ChangeRequest? _submitted;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _useTemplate();
  }

  @override
  void dispose() {
    _id.dispose();
    _payload.dispose();
    _reason.dispose();
    super.dispose();
  }

  void _useTemplate() {
    final (_, id, example) = _tables[_table]!;
    _id.text = id;
    _payload.text = const JsonEncoder.withIndent('  ').convert(example);
    _jsonError = null;
  }

  Json? _parse() {
    try {
      final v = jsonDecode(_payload.text);
      if (v is! Map<String, dynamic>) throw const FormatException('Must be a JSON object { ... }');
      return v;
    } on FormatException catch (e) {
      setState(() => _jsonError = e.message);
      return null;
    }
  }

  Future<void> _submit() async {
    final payload = _parse();
    if (payload == null) return;
    if (_id.text.trim().isEmpty || _reason.text.trim().isEmpty) {
      showSnack(context, 'Fill in the ID and why the change is needed', error: true);
      return;
    }
    setState(() {
      _busy = true;
      _jsonError = null;
    });
    try {
      final req = await context.api.submitChange(_table, _id.text.trim(), payload, _reason.text.trim());
      setState(() => _submitted = req);
    } on ApiException catch (e) {
      if (mounted) showSnack(context, e.message, error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return PageBody(
      title: 'Suggest a fix',
      subtitle: 'Scheme amounts, deadlines and course links change often. Propose a correction with the official source; '
          'a district admin reviews it before any student sees it.',
      children: [
        if (_submitted != null) ...[
          Card(
            color: StatusColors.good.withValues(alpha: 0.08),
            child: ListTile(
              contentPadding: const EdgeInsets.all(16),
              leading: const Icon(Icons.check_circle, color: StatusColors.good, size: 32),
              title: const Text('Sent for review', style: TextStyle(fontWeight: FontWeight.w700)),
              subtitle: Text('${humanize(_submitted!.targetTable)} "${_submitted!.targetId}" · request ${_submitted!.id.substring(0, 8)}'),
              trailing: TextButton(onPressed: () => setState(() => _submitted = null), child: const Text('Suggest another')),
            ),
          ),
          const SizedBox(height: 20),
        ],
        SectionCard(
          title: 'What needs fixing?',
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Wrap(spacing: 8, runSpacing: 8, children: [
              for (final e in _tables.entries)
                ChoiceChip(
                  label: Text(e.value.$1),
                  selected: _table == e.key,
                  onSelected: (_) => setState(() {
                    _table = e.key;
                    _useTemplate();
                  }),
                ),
            ]),
            const SizedBox(height: 16),
            SizedBox(
              width: 360,
              child: TextField(
                controller: _id,
                decoration: const InputDecoration(labelText: 'ID', helperText: 'Existing ID to correct it, or a new short ID to add one'),
              ),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _payload,
              minLines: 8,
              maxLines: 20,
              style: const TextStyle(fontFamily: 'monospace', fontSize: 13),
              decoration: InputDecoration(
                labelText: 'Fields to set (JSON)',
                helperText: 'Keep only the fields you are changing. Money is whole rupees; wages are per month; dates are YYYY-MM-DD.',
                helperMaxLines: 2,
                errorText: _jsonError,
                alignLabelWithHint: true,
              ),
              onChanged: (_) => _jsonError == null ? null : setState(() => _jsonError = null),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _reason,
              maxLines: 2,
              decoration: const InputDecoration(labelText: 'Why? Include the official source', hintText: '2026 notice raised the amount: https://...'),
            ),
            const SizedBox(height: 20),
            Row(children: [
              FilledButton.icon(
                onPressed: _busy ? null : _submit,
                icon: _busy ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.send),
                label: const Text('Send for review'),
              ),
              const SizedBox(width: 12),
              TextButton(onPressed: () => setState(_useTemplate), child: const Text('Reset to example')),
            ]),
          ]),
        ),
      ],
    );
  }
}
