/// Cost, payback and salary for a career path (server: GET /careers/{id}/cost, `costs` on /careers/me).
///
/// Every number is worked out by the server from sourced data, never by an LLM. Money is whole rupees;
/// salary and stipends are per month. Field names follow the server's JSON.
library;

import 'models.dart' show Json;

int _int(Object? v) => v is num ? v.toInt() : 0;

int? _intOrNull(Object? v) => v is num ? v.toInt() : null;

List<T> _list<T>(Object? v, T Function(Json) f) => [
  for (final e in (v as List? ?? const [])) f(e as Json),
];

/// Where a figure comes from, when it was checked, and whether it is official or an estimate.
class MoneySourceData {
  const MoneySourceData({
    required this.name,
    required this.url,
    required this.checked,
    required this.basis,
    this.note,
  });

  factory MoneySourceData.fromJson(Json j) => MoneySourceData(
    name: (j['name'] as String?) ?? '',
    url: (j['url'] as String?) ?? '',
    checked: (j['checked'] as String?) ?? '',
    basis: (j['basis'] as String?) ?? 'estimate',
    note: j['note'] as String?,
  );

  final String name;
  final String url;

  /// The date it was read, "2026-11-27".
  final String checked;

  /// "official" or "estimate".
  final String basis;
  final String? note;

  bool get official => basis == 'official';
}

/// One part of the cost, or money coming in, as a range.
class CostPartData {
  const CostPartData({
    required this.low,
    required this.high,
    this.sources = const [],
    this.note,
  });

  factory CostPartData.fromJson(Json j) => CostPartData(
    low: _int(j['low']),
    high: _int(j['high']),
    sources: _list(j['sources'], MoneySourceData.fromJson),
    note: j['note'] as String?,
  );

  static const zero = CostPartData(low: 0, high: 0);

  final int low;
  final int high;
  final List<MoneySourceData> sources;
  final String? note;

  /// The middle of the range, for one bar on a chart.
  int get mid => (low + high) ~/ 2;
}

/// What one scheme from the student's Find money check is worth on this route.
class SchemeShareData {
  const SchemeShareData({
    required this.schemeId,
    required this.name,
    required this.status,
    required this.perYear,
    required this.years,
    required this.rupees,
    required this.reason,
    this.sources = const [],
  });

  factory SchemeShareData.fromJson(Json j) => SchemeShareData(
    schemeId: (j['scheme_id'] as String?) ?? '',
    name: (j['name'] as String?) ?? '',
    status: (j['status'] as String?) ?? 'not_counted',
    perYear: _int(j['per_year']),
    years: _int(j['years']),
    rupees: _int(j['rupees']),
    reason: (j['reason'] as String?) ?? '',
    sources: _list(j['sources'], MoneySourceData.fromJson),
  );

  final String schemeId;

  /// The official name, never translated.
  final String name;

  /// counted (subtracted), need_checking (shown apart) or not_counted.
  final String status;
  final int perYear;
  final int years;

  /// What is subtracted from the cost (0 unless counted).
  final int rupees;
  final String reason;
  final List<MoneySourceData> sources;
}

class PaybackData {
  const PaybackData({required this.pay, this.month});

  factory PaybackData.fromJson(Json j) =>
      PaybackData(pay: _int(j['pay']), month: _intOrNull(j['month']));

  /// Monthly starting pay used.
  final int pay;

  /// Months after starting work until pay covers the net cost; 0 = nothing owed; null = not within 10 years.
  final int? month;
}

class RouteCostData {
  const RouteCostData({
    required this.routeId,
    required this.label,
    required this.months,
    required this.where,
    required this.fees,
    required this.exams,
    required this.materials,
    required this.living,
    required this.stipend,
    required this.scholarships,
    this.schemes = const [],
    required this.costLow,
    required this.costHigh,
    required this.netLow,
    required this.netHigh,
    this.paybackLowPay,
    this.paybackTypicalPay,
    this.missing = const [],
    this.note,
  });

  factory RouteCostData.fromJson(Json j) {
    CostPartData part(String key) => j[key] is Map
        ? CostPartData.fromJson(j[key] as Json)
        : CostPartData.zero;
    PaybackData? payback(String key) =>
        j[key] is Map ? PaybackData.fromJson(j[key] as Json) : null;
    return RouteCostData(
      routeId: (j['route_id'] as String?) ?? '',
      label: (j['label'] as String?) ?? '',
      months: _int(j['months']),
      where: (j['where'] as String?) ?? '',
      fees: part('fees'),
      exams: part('exams'),
      materials: part('materials'),
      living: part('living'),
      stipend: part('stipend'),
      scholarships: _int(j['scholarships']),
      schemes: _list(j['schemes'], SchemeShareData.fromJson),
      costLow: _int(j['cost_low']),
      costHigh: _int(j['cost_high']),
      netLow: _int(j['net_low']),
      netHigh: _int(j['net_high']),
      paybackLowPay: payback('payback_low_pay'),
      paybackTypicalPay: payback('payback_typical_pay'),
      missing: [for (final m in (j['missing'] as List? ?? const [])) '$m'],
      note: j['note'] as String?,
    );
  }

  final String routeId;
  final String label;

  /// Months of study or training before paid work.
  final int months;
  final String where;
  final CostPartData fees;
  final CostPartData exams;
  final CostPartData materials;

  /// Daily travel or a hostel over the months of study.
  final CostPartData living;

  /// Paid to the student while training.
  final CostPartData stipend;

  /// Counted schemes only.
  final int scholarships;
  final List<SchemeShareData> schemes;
  final int costLow;
  final int costHigh;
  final int netLow;
  final int netHigh;
  final PaybackData? paybackLowPay;
  final PaybackData? paybackTypicalPay;

  /// Parts with no sourced figure yet: fees, exams, materials, salary.
  final List<String> missing;
  final String? note;
}

class SalaryRangeData {
  const SalaryRangeData({
    required this.low,
    required this.high,
    this.sources = const [],
  });

  factory SalaryRangeData.fromJson(Json j) => SalaryRangeData(
    low: _int(j['low']),
    high: _int(j['high']),
    sources: _list(j['sources'], MoneySourceData.fromJson),
  );

  /// Monthly rupees.
  final int low;
  final int high;
  final List<MoneySourceData> sources;
}

class SalaryData {
  const SalaryData({required this.start, this.later, this.note});

  factory SalaryData.fromJson(Json j) => SalaryData(
    start: SalaryRangeData.fromJson(j['start'] as Json),
    later: j['later'] is Map
        ? SalaryRangeData.fromJson(j['later'] as Json)
        : null,
    note: j['note'] as String?,
  );

  final SalaryRangeData start;

  /// After 3 to 5 years.
  final SalaryRangeData? later;
  final String? note;
}

class CareerCostData {
  const CareerCostData({
    required this.careerId,
    required this.title,
    required this.available,
    this.message,
    this.routes = const [],
    this.salary,
    this.eligibilityCheckedAt,
    this.assumptions = const [],
    this.horizonMonths = 120,
  });

  factory CareerCostData.fromJson(Json j) => CareerCostData(
    careerId: (j['career_id'] as String?) ?? '',
    title: (j['title'] as String?) ?? '',
    available: j['available'] == true,
    message: j['message'] as String?,
    routes: _list(j['routes'], RouteCostData.fromJson),
    salary: j['salary'] is Map
        ? SalaryData.fromJson(j['salary'] as Json)
        : null,
    eligibilityCheckedAt: DateTime.tryParse(
      (j['eligibility_checked_at'] as String?) ?? '',
    ),
    assumptions: _list(j['assumptions'], MoneySourceData.fromJson),
    horizonMonths: _intOrNull(j['horizon_months']) ?? 120,
  );

  final String careerId;
  final String title;

  /// False when the path has no cost data yet; then [message] says so.
  final bool available;
  final String? message;
  final List<RouteCostData> routes;
  final SalaryData? salary;

  /// When the Find money check used for scholarships was made; null if the student has none.
  final DateTime? eligibilityCheckedAt;
  final List<MoneySourceData> assumptions;
  final int horizonMonths;
}

/// Net cost and payback for the route on a plan card.
class CostSummaryData {
  const CostSummaryData({
    required this.careerId,
    required this.routeId,
    required this.netLow,
    required this.netHigh,
    this.paybackMonth,
    this.paybackMonthLowPay,
    required this.hasSalary,
  });

  factory CostSummaryData.fromJson(Json j) => CostSummaryData(
    careerId: (j['career_id'] as String?) ?? '',
    routeId: (j['route_id'] as String?) ?? '',
    netLow: _int(j['net_low']),
    netHigh: _int(j['net_high']),
    paybackMonth: _intOrNull(j['payback_month']),
    paybackMonthLowPay: _intOrNull(j['payback_month_low_pay']),
    hasSalary: j['has_salary'] == true,
  );

  final String careerId;
  final String routeId;
  final int netLow;
  final int netHigh;

  /// At typical starting pay; null when not within 10 years or no salary data.
  final int? paybackMonth;
  final int? paybackMonthLowPay;
  final bool hasSalary;
}
