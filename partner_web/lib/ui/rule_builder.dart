import 'dart:convert';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

/// Facts a partner may use in an opening's "who can apply" rule (rules/SPEC.md operators only).
/// Sensitive facts (caste category, religion) are deliberately not offered here.
class RuleFact {
  const RuleFact(this.key, this.label, {this.choices, this.numeric = false, this.unit});

  final String key;
  final String label;
  final List<String>? choices;
  final bool numeric;
  final String? unit;
}

const ruleFacts = [
  RuleFact('class', 'Class', numeric: true),
  RuleFact('gender', 'Gender', choices: ['female', 'male', 'other']),
  RuleFact('school_type', 'School type', choices: ['government', 'aided', 'local_body', 'private']),
  RuleFact('family_income', 'Family income', numeric: true, unit: '₹ a year'),
];

class _Condition {
  _Condition(this.fact) : op = fact.numeric ? '>=' : '==';

  RuleFact fact;
  String op;
  String text = '';
  Set<String> picked = {};

  Json? toJson() {
    final variable = {'var': fact.key};
    if (fact.choices != null) {
      if (picked.isEmpty) return null;
      return picked.length == 1 ? {'==': [variable, picked.first]} : {'in': [variable, picked.toList()]};
    }
    if (op == 'in') {
      final values = text.split(',').map((s) => int.tryParse(s.trim())).whereType<int>().toList();
      return values.isEmpty ? null : {'in': [variable, values]};
    }
    final n = int.tryParse(text.trim());
    return n == null ? null : {op: [variable, n]};
  }
}

/// Lets a partner say "Class is one of 10, 11, 12" and "Gender is female" without touching JSON Logic.
class RuleBuilder extends StatefulWidget {
  const RuleBuilder({super.key, required this.onChanged});

  final ValueChanged<Json?> onChanged;

  @override
  State<RuleBuilder> createState() => _RuleBuilderState();
}

class _RuleBuilderState extends State<RuleBuilder> {
  final List<_Condition> _conditions = [];

  Json? get _rule {
    final parts = _conditions.map((c) => c.toJson()).whereType<Json>().toList();
    if (parts.isEmpty) return null;
    return parts.length == 1 ? parts.first : {'and': parts};
  }

  void _changed() {
    setState(() {});
    widget.onChanged(_rule);
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final rule = _rule;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (_conditions.isEmpty)
        Text('Anyone in the district can apply.', style: TextStyle(color: scheme.onSurfaceVariant)),
      for (final (i, c) in _conditions.indexed)
        Padding(
          key: ObjectKey(c),
          padding: const EdgeInsets.only(bottom: 12),
          child: Wrap(spacing: 12, runSpacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: [
            SizedBox(
              width: 170,
              child: DropdownButtonFormField<String>(
                initialValue: c.fact.key,
                decoration: const InputDecoration(isDense: true),
                items: [for (final f in ruleFacts) DropdownMenuItem(value: f.key, child: Text(f.label))],
                onChanged: (k) {
                  c.fact = ruleFacts.firstWhere((f) => f.key == k);
                  c.op = c.fact.numeric ? '>=' : '==';
                  c.text = '';
                  c.picked = {};
                  _changed();
                },
              ),
            ),
            if (c.fact.numeric) ...[
              SizedBox(
                width: 160,
                child: DropdownButtonFormField<String>(
                  key: ValueKey('op-${c.fact.key}-$i'),
                  initialValue: c.op,
                  decoration: const InputDecoration(isDense: true),
                  items: const [
                    DropdownMenuItem(value: '>=', child: Text('is at least')),
                    DropdownMenuItem(value: '<=', child: Text('is at most')),
                    DropdownMenuItem(value: 'in', child: Text('is one of')),
                  ],
                  onChanged: (v) {
                    c.op = v!;
                    _changed();
                  },
                ),
              ),
              SizedBox(
                width: 180,
                child: TextFormField(
                  key: ValueKey('val-${c.fact.key}-$i'),
                  initialValue: c.text,
                  decoration: InputDecoration(isDense: true, hintText: c.op == 'in' ? '10, 11, 12' : '10', suffixText: c.fact.unit),
                  onChanged: (v) {
                    c.text = v;
                    _changed();
                  },
                ),
              ),
            ] else
              Wrap(spacing: 6, children: [
                const Text('is '),
                for (final choice in c.fact.choices!)
                  FilterChip(
                    label: Text(humanize(choice)),
                    selected: c.picked.contains(choice),
                    onSelected: (on) {
                      on ? c.picked.add(choice) : c.picked.remove(choice);
                      _changed();
                    },
                  ),
              ]),
            IconButton(
              tooltip: 'Remove condition',
              onPressed: () {
                _conditions.removeAt(i);
                _changed();
              },
              icon: const Icon(Icons.close),
            ),
          ]),
        ),
      Row(children: [
        TextButton.icon(
          onPressed: _conditions.length >= ruleFacts.length * 2
              ? null
              : () {
                  _conditions.add(_Condition(ruleFacts.first));
                  _changed();
                },
          icon: const Icon(Icons.add),
          label: Text(_conditions.isEmpty ? 'Add a condition' : 'Add another condition'),
        ),
      ]),
      if (rule != null) ...[
        const SizedBox(height: 8),
        Text('Students see: ${describeRule(rule)}', style: TextStyle(color: scheme.primary, fontWeight: FontWeight.w600)),
        ExpansionTile(
          tilePadding: EdgeInsets.zero,
          title: const Text('Rule as JSON Logic', style: TextStyle(fontSize: 13)),
          children: [SelectableText(const JsonEncoder.withIndent('  ').convert(rule), style: const TextStyle(fontFamily: 'monospace', fontSize: 12))],
        ),
      ],
    ]);
  }
}

const _opText = {'==': 'is', '!=': 'is not', '<': 'is below', '<=': 'is at most', '>': 'is above', '>=': 'is at least', 'in': 'is one of'};

String _value(Object? v) => v is List ? v.map(_value).join(', ') : humanize('$v');

/// Plain-language version of a rule, mirroring server/app/services/rules.py describe().
String describeRule(Json? rule) {
  if (rule == null || rule.isEmpty) return 'anyone can apply';
  final op = rule.keys.first;
  final args = rule[op] is List ? rule[op] as List : [rule[op]];
  if (op == 'and' || op == 'or') return args.map((a) => describeRule(a as Json)).join(op == 'and' ? ' and ' : ' or ');
  if (op == '!') return 'not (${describeRule(args.first as Json)})';
  if (args.length == 2 && args.first is Map && (args.first as Map).containsKey('var')) {
    final variable = (args.first as Map)['var'];
    final name = variable is List ? '${variable.first}' : '$variable';
    return '${humanize(name).toLowerCase()} ${_opText[op] ?? op} ${_value(args[1])}';
  }
  return jsonEncode(rule);
}
