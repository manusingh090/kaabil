/// Three-valued JSON Logic evaluator. Spec: rules/SPEC.md
/// Owner: workstream D. Must match server/app/services/rules.py on every test vector.
library;

enum Tri { isTrue, isFalse, unknown }

enum Eligibility { eligible, maybe, no }

class RuleResult {
  const RuleResult(this.eligibility, {this.askFact});

  final Eligibility eligibility;

  /// Set only when [eligibility] is [Eligibility.maybe].
  final String? askFact;
}

/// Evaluates one scheme or listing rule against a student's facts.
RuleResult evaluateRule(
  Map<String, dynamic> rule,
  Map<String, dynamic> facts, {
  List<String> factsNeeded = const [],
}) {
  throw UnimplementedError('Rule evaluator lands on day 2 (workstream D). See rules/SPEC.md');
}
