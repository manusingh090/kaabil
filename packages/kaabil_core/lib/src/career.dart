/// Plan my path (server: /careers and career cards in /chat/turn). Field names follow the server's JSON.
///
/// Facts on a card (route, cost, pay) come from the checked catalogue; `why`, `watchOuts`,
/// `firstSteps` and `headline` are written by the Career Agent in English, with money removed.
library;

import 'career_money.dart';
import 'models.dart' show Json;

List<String> _strings(Object? v) => v is List ? v.map((e) => '$e').toList() : const [];

int _int(Object? v) => v is num ? v.toInt() : 0;

/// How a student can reach a path: now, after the current class or course, with a step first, or blocked.
enum RouteStatus {
  now,
  afterCurrent,
  withStep,
  blocked;

  static RouteStatus parse(Object? v) => switch (v) {
        'now' => now,
        'after_current' => afterCurrent,
        'with_step' => withStep,
        _ => blocked,
      };
}

class WhyPoint {
  const WhyPoint({required this.point, this.quote});

  factory WhyPoint.fromJson(Json j) => WhyPoint(point: (j['point'] as String?) ?? '', quote: j['quote'] as String?);

  final String point;

  /// The student's own words the point rests on.
  final String? quote;
}

/// The route shown on a card.
class CareerRouteCardData {
  const CareerRouteCardData({
    required this.id,
    required this.label,
    required this.where,
    required this.duration,
    required this.costMin,
    required this.costMax,
    this.costNote,
    this.steps = const [],
    required this.status,
    this.statusReasons = const [],
  });

  factory CareerRouteCardData.fromJson(Json j) => CareerRouteCardData(
        id: j['id'] as String,
        label: (j['label'] as String?) ?? '',
        where: (j['where'] as String?) ?? '',
        duration: (j['duration'] as String?) ?? '',
        costMin: _int(j['cost_min']),
        costMax: _int(j['cost_max']),
        costNote: j['cost_note'] as String?,
        steps: _strings(j['steps']),
        status: RouteStatus.parse(j['status']),
        statusReasons: _strings(j['status_reasons']),
      );

  final String id;
  final String label;

  /// local, district, city, online or distance.
  final String where;
  final String duration;

  /// Whole rupees, from the catalogue.
  final int costMin;
  final int costMax;
  final String? costNote;
  final List<String> steps;
  final RouteStatus status;
  final List<String> statusReasons;
}

/// One suggested path.
class CareerCardData {
  const CareerCardData({
    required this.careerId,
    required this.title,
    required this.sector,
    required this.stem,
    this.workType = const [],
    required this.summary,
    required this.fit,
    this.addedBy = 'agent',
    required this.route,
    this.watchOuts = const [],
    this.why = const [],
    this.firstSteps = const [],
    this.headline,
    required this.earnAfter,
    required this.payStart,
    required this.payBasis,
  });

  factory CareerCardData.fromJson(Json j) => CareerCardData(
        careerId: j['career_id'] as String,
        title: (j['title'] as String?) ?? '',
        sector: (j['sector'] as String?) ?? '',
        stem: (j['stem'] as bool?) ?? false,
        workType: _strings(j['work_type']),
        summary: (j['summary'] as String?) ?? '',
        fit: (j['fit'] as String?) ?? 'possible',
        addedBy: (j['added_by'] as String?) ?? 'agent',
        route: CareerRouteCardData.fromJson(j['route'] as Json),
        watchOuts: _strings(j['watch_outs']),
        why: [for (final w in (j['why'] as List? ?? const [])) WhyPoint.fromJson(w as Json)],
        firstSteps: _strings(j['first_steps']),
        headline: j['headline'] as String?,
        earnAfter: (j['earn_after'] as String?) ?? '',
        payStart: (j['pay_start'] as String?) ?? '',
        payBasis: (j['pay_basis'] as String?) ?? 'estimate',
      );

  final String careerId;

  /// In the student's language when the catalogue has it.
  final String title;
  final String sector;
  final bool stem;

  /// government, private, self-employment.
  final List<String> workType;
  final String summary;

  /// strong, good or possible.
  final String fit;

  /// agent, you_named_it (the student named this goal) or balance (added so non-STEM paths are shown).
  final String addedBy;
  final CareerRouteCardData route;
  final List<String> watchOuts;
  final List<WhyPoint> why;
  final List<String> firstSteps;
  final String? headline;
  final String earnAfter;
  final String payStart;

  /// official or estimate.
  final String payBasis;
}

class RuledOutData {
  const RuledOutData({required this.careerId, required this.title, required this.reason});

  factory RuledOutData.fromJson(Json j) => RuledOutData(
        careerId: j['career_id'] as String,
        title: (j['title'] as String?) ?? '',
        reason: (j['reason'] as String?) ?? '',
      );

  final String careerId;
  final String title;
  final String reason;
}

/// `GET /careers/me`: the latest plan.
class CareerPlanData {
  const CareerPlanData({
    required this.summary,
    this.cards = const [],
    this.ruledOut = const [],
    this.excluded = const [],
    this.costs = const [],
  });

  factory CareerPlanData.fromJson(Json j) => CareerPlanData(
        summary: (j['summary'] as String?) ?? '',
        cards: [for (final c in (j['cards'] as List? ?? const [])) CareerCardData.fromJson(c as Json)],
        ruledOut: [for (final r in (j['ruled_out'] as List? ?? const [])) RuledOutData.fromJson(r as Json)],
        excluded: _strings(j['excluded']),
        costs: [for (final c in (j['costs'] as List? ?? const [])) CostSummaryData.fromJson(c as Json)],
      );

  final String summary;
  final List<CareerCardData> cards;
  final List<RuledOutData> ruledOut;

  /// Paths the student said do not fit.
  final List<String> excluded;

  /// Net cost and payback for each card's route that has cost data.
  final List<CostSummaryData> costs;
}

class LinkData {
  const LinkData({required this.name, required this.url, this.checked});

  factory LinkData.fromJson(Json j) =>
      LinkData(name: (j['name'] as String?) ?? '', url: (j['url'] as String?) ?? '', checked: j['checked'] as String?);

  final String name;
  final String url;

  /// For sources: how the fact was checked.
  final String? checked;
}

/// One route of a path, with this student's status.
class RouteForMe {
  const RouteForMe({
    required this.id,
    required this.label,
    required this.where,
    required this.duration,
    required this.costMin,
    required this.costMax,
    this.costNote,
    this.steps = const [],
    required this.status,
    this.reasons = const [],
    this.watchOuts = const [],
  });

  factory RouteForMe.fromJson(Json j) => RouteForMe(
        id: j['id'] as String,
        label: (j['label'] as String?) ?? '',
        where: (j['where'] as String?) ?? '',
        duration: (j['duration'] as String?) ?? '',
        costMin: _int(j['cost_min']),
        costMax: _int(j['cost_max']),
        costNote: j['cost_note'] as String?,
        steps: _strings(j['steps']),
        status: RouteStatus.parse(j['status']),
        reasons: _strings(j['reasons']),
        watchOuts: _strings(j['watch_outs']),
      );

  final String id;
  final String label;
  final String where;
  final String duration;
  final int costMin;
  final int costMax;
  final String? costNote;
  final List<String> steps;
  final RouteStatus status;
  final List<String> reasons;
  final List<String> watchOuts;
}

/// `GET /careers/{id}`: one path in full.
class CareerPathData {
  const CareerPathData({
    required this.careerId,
    required this.title,
    required this.sector,
    required this.stem,
    this.workType = const [],
    required this.summary,
    this.routes = const [],
    this.learn = const [],
    this.ladder = const [],
    required this.payStart,
    required this.payBasis,
    this.payNote,
    required this.earnAfter,
    this.skillsNow = const [],
    this.freeLearning = const [],
    this.sources = const [],
    this.stateLink,
  });

  factory CareerPathData.fromJson(Json j) {
    final pay = (j['pay'] as Json?) ?? const {};
    return CareerPathData(
      careerId: j['career_id'] as String,
      title: (j['title'] as String?) ?? '',
      sector: (j['sector'] as String?) ?? '',
      stem: (j['stem'] as bool?) ?? false,
      workType: _strings(j['work_type']),
      summary: (j['summary'] as String?) ?? '',
      routes: [for (final r in (j['routes'] as List? ?? const [])) RouteForMe.fromJson(r as Json)],
      learn: _strings(j['learn']),
      ladder: _strings(j['ladder']),
      payStart: (pay['start'] as String?) ?? '',
      payBasis: (pay['basis'] as String?) ?? 'estimate',
      payNote: pay['note'] as String?,
      earnAfter: (j['earn_after'] as String?) ?? '',
      skillsNow: _strings(j['skills_now']),
      freeLearning: [for (final l in (j['free_learning'] as List? ?? const [])) LinkData.fromJson(l as Json)],
      sources: [for (final s in (j['sources'] as List? ?? const [])) LinkData.fromJson(s as Json)],
      stateLink: j['state_link'] is Json ? LinkData.fromJson(j['state_link'] as Json) : null,
    );
  }

  final String careerId;
  final String title;
  final String sector;
  final bool stem;
  final List<String> workType;
  final String summary;
  final List<RouteForMe> routes;

  /// What you study.
  final List<String> learn;

  /// What you can become, step by step.
  final List<String> ladder;
  final String payStart;
  final String payBasis;
  final String? payNote;
  final String earnAfter;
  final List<String> skillsNow;
  final List<LinkData> freeLearning;
  final List<LinkData> sources;

  /// The recruitment board for the student's state.
  final LinkData? stateLink;
}
