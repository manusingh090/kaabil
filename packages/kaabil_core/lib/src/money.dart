/// Find money (server: /eligibility/me, /schemes and scheme cards in /chat/turn).
///
/// Every amount, date, clause and link comes from the server's checked catalogue. Statuses are only
/// eligible / not_eligible / not_sure: never "you will get it".
library;

import 'models.dart' show Json;

DateTime? _day(Object? v) => v is String ? DateTime.tryParse(v) : null;

/// met, not_met or not_sure.
enum Verdict {
  met,
  notMet,
  notSure;

  static Verdict parse(Object? v) => switch (v) {
        'met' => met,
        'not_met' => notMet,
        _ => notSure,
      };
}

/// eligible, not_eligible or not_sure.
enum SchemeStatus {
  eligible,
  notEligible,
  notSure;

  static SchemeStatus parse(Object? v) => switch (v) {
        'eligible' => eligible,
        'not_eligible' => notEligible,
        _ => notSure,
      };
}

class ClauseData {
  const ClauseData({required this.clauseId, required this.text, required this.sourceUrl});

  factory ClauseData.fromJson(Json j) => ClauseData(
        clauseId: (j['clause_id'] as String?) ?? '',
        text: (j['text'] as String?) ?? '',
        sourceUrl: (j['source_url'] as String?) ?? '',
      );

  final String clauseId;

  /// The official words, never translated.
  final String text;
  final String sourceUrl;
}

/// One criterion of one scheme: what the AI judged, what the rule said, the final verdict, the clause.
class CriterionData {
  const CriterionData({
    required this.id,
    required this.text,
    required this.aiVerdict,
    this.ruleVerdict,
    required this.finalVerdict,
    required this.clause,
    required this.reason,
  });

  factory CriterionData.fromJson(Json j) => CriterionData(
        id: (j['criterion_id'] as String?) ?? '',
        text: (j['text'] as String?) ?? '',
        aiVerdict: Verdict.parse(j['ai_verdict']),
        ruleVerdict: j['rule_verdict'] == null ? null : Verdict.parse(j['rule_verdict']),
        finalVerdict: Verdict.parse(j['final']),
        clause: ClauseData.fromJson((j['clause'] as Json?) ?? const {}),
        reason: (j['reason'] as String?) ?? '',
      );

  final String id;
  final String text;
  final Verdict aiVerdict;

  /// Null when no hard rule covers this criterion.
  final Verdict? ruleVerdict;
  final Verdict finalVerdict;
  final ClauseData clause;
  final String reason;
}

class AmountData {
  const AmountData({required this.label, required this.rupees, required this.period});

  factory AmountData.fromJson(Json j) => AmountData(
        label: (j['label'] as String?) ?? '',
        rupees: (j['rupees'] as num?)?.toInt() ?? 0,
        period: (j['period'] as String?) ?? 'year',
      );

  final String label;
  final int rupees;

  /// one_time, month or year.
  final String period;
}

class DocumentData {
  const DocumentData({required this.id, required this.name});

  factory DocumentData.fromJson(Json j) =>
      DocumentData(id: (j['document_id'] as String?) ?? '', name: (j['name'] as String?) ?? '');

  final String id;
  final String name;
}

/// One scholarship, checked for this student.
class SchemeResultData {
  const SchemeResultData({
    required this.schemeId,
    required this.schemeName,
    required this.shortName,
    required this.benefit,
    required this.status,
    this.needsTeacherCheck = false,
    this.criteria = const [],
    this.documents = const [],
    this.amounts = const [],
    this.opensOn,
    this.closesOn,
    this.nextRoundNote,
    this.deadlinePassed = false,
    required this.applyUrl,
  });

  factory SchemeResultData.fromJson(Json j) {
    final deadline = (j['deadline'] as Json?) ?? const {};
    final name = (j['scheme_name'] as String?) ?? '';
    return SchemeResultData(
      schemeId: (j['scheme_id'] as String?) ?? '',
      schemeName: name,
      shortName: ((j['short_name'] as String?)?.isNotEmpty ?? false) ? j['short_name'] as String : name,
      benefit: (j['benefit'] as String?) ?? '',
      status: SchemeStatus.parse(j['status']),
      needsTeacherCheck: (j['needs_teacher_check'] as bool?) ?? false,
      criteria: [for (final c in (j['criteria'] as List? ?? const [])) CriterionData.fromJson(c as Json)],
      documents: [for (final d in (j['missing_documents'] as List? ?? const [])) DocumentData.fromJson(d as Json)],
      amounts: [for (final a in (j['amounts'] as List? ?? const [])) AmountData.fromJson(a as Json)],
      opensOn: _day(deadline['opens_on']),
      closesOn: _day(deadline['closes_on']),
      nextRoundNote: deadline['next_round_note'] as String?,
      deadlinePassed: (j['deadline_passed'] as bool?) ?? false,
      applyUrl: (j['apply_url'] as String?) ?? '',
    );
  }

  final String schemeId;

  /// The official name, never translated.
  final String schemeName;
  final String shortName;
  final String benefit;
  final SchemeStatus status;
  final bool needsTeacherCheck;
  final List<CriterionData> criteria;
  final List<DocumentData> documents;
  final List<AmountData> amounts;
  final DateTime? opensOn;
  final DateTime? closesOn;
  final String? nextRoundNote;
  final bool deadlinePassed;

  /// Official .gov.in link.
  final String applyUrl;
}

/// `GET /eligibility/me`: the latest check.
class EligibilityData {
  const EligibilityData({required this.summary, this.results = const []});

  factory EligibilityData.fromJson(Json j) => EligibilityData(
        summary: (j['summary'] as String?) ?? '',
        results: [for (final r in (j['results'] as List? ?? const [])) SchemeResultData.fromJson(r as Json)],
      );

  final String summary;
  final List<SchemeResultData> results;
}
