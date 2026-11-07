/// Models for the student and teacher app (Kahani, Kaabil Card, Career GPS, Haq, missions, wallet, teacher mode).
/// Pure Dart. Field names follow infra/openapi.yaml.
library;

import 'models.dart';

DateTime? _date(Object? v) => v == null ? null : DateTime.tryParse(v as String);
List<String> _strings(Object? v) => (v as List? ?? const []).map((e) => '$e').toList();
int? _int(Object? v) => v == null ? null : (v as num).toInt();
Json _obj(Object? v) => v is Map ? v.cast<String, dynamic>() : <String, dynamic>{};

// ---------------------------------------------------------------- Kahani and profile

class KahaniTurn {
  const KahaniTurn({required this.question, this.answer = ''});

  factory KahaniTurn.fromJson(Json j) => KahaniTurn(question: j['question'] as String? ?? '', answer: j['answer'] as String? ?? '');

  final String question;
  final String answer;

  KahaniTurn withAnswer(String a) => KahaniTurn(question: question, answer: a);

  Json toJson() => {'question': question, 'answer': answer};
}

/// A skill the server spotted in the student's answers so far.
class KnownSkill {
  const KnownSkill({required this.skillId, required this.quote});

  factory KnownSkill.fromJson(Json j) => KnownSkill(skillId: j['skill_id'] as String, quote: j['quote'] as String? ?? '');

  final String skillId;
  final String quote;
}

/// POST /kahani/next.
class KahaniStep {
  KahaniStep({
    required this.transcript,
    required this.question,
    required this.topic,
    required this.done,
    required this.turns,
    required this.skills,
    required this.facts,
    required this.missingTopics,
    required this.source,
  });

  factory KahaniStep.fromJson(Json j) {
    final known = _obj(j['known']);
    return KahaniStep(
      transcript: j['transcript'] as String? ?? '',
      question: j['question'] as String?,
      topic: j['topic'] as String?,
      done: j['done'] as bool? ?? false,
      turns: _int(known['turns']) ?? 0,
      skills: (known['skills'] as List? ?? const []).map((s) => KnownSkill.fromJson(s as Json)).toList(),
      facts: _obj(known['facts']).map((k, v) => MapEntry(k, '$v')),
      missingTopics: _strings(j['missing_topics']),
      source: j['source'] as String? ?? 'question_bank',
    );
  }

  final String transcript;
  final String? question;
  final String? topic;
  final bool done;
  final int turns;
  final List<KnownSkill> skills;

  /// Safe facts only (class, subjects, place, family_work, interests, hopes, strengths).
  final Map<String, String> facts;
  final List<String> missingTopics;

  /// "llm" or "question_bank".
  final String source;
}

class ProfileSkill {
  const ProfileSkill({required this.skillId, required this.quote, required this.name, this.confidence = 0.7});

  factory ProfileSkill.fromJson(Json j) => ProfileSkill(
        skillId: j['skill_id'] as String,
        quote: j['quote'] as String? ?? '',
        name: j['name'] as String? ?? '',
        confidence: (j['confidence'] as num?)?.toDouble() ?? 0.7,
      );

  final String skillId;
  final String quote;
  final String name;
  final double confidence;

  String get label => name.isEmpty ? skillId.replaceAll('_', ' ') : name;

  Json toJson() => {'skill_id': skillId, 'quote': quote, 'confidence': confidence};
}

/// GET/PUT /profile/me, POST /profile/extract.
class StudentProfile {
  StudentProfile({
    required this.facts,
    required this.skills,
    required this.interests,
    required this.constraints,
    required this.source,
    required this.version,
  });

  factory StudentProfile.fromJson(Json j) => StudentProfile(
        facts: _obj(j['facts']),
        skills: (j['skills'] as List? ?? const []).map((s) => ProfileSkill.fromJson(s as Json)).toList(),
        interests: _obj(j['interests']),
        constraints: _obj(j['constraints']),
        source: j['source'] as String? ?? '',
        version: _int(j['version']) ?? 0,
      );

  final Json facts;
  final List<ProfileSkill> skills;
  final Json interests;
  final Json constraints;
  final String source;
  final int version;

  int? get grade => facts['class'] is num ? (facts['class'] as num).toInt() : null;

  /// True once a Kahani story (or teacher entry) has produced at least one skill or interest.
  bool get hasStory => skills.isNotEmpty || (interests['text'] as String? ?? '').isNotEmpty || version > 1;

  Json toJson() => {
        'facts': facts,
        'skills': skills.map((s) => s.toJson()).toList(),
        'interests': interests,
        'constraints': constraints,
        'source': source,
        'version': version,
      };
}

// ---------------------------------------------------------------- Career GPS and plans

class CareerCard {
  CareerCard({
    required this.id,
    required this.title,
    required this.titleLocal,
    required this.trainMonths,
    required this.trainCostInr,
    required this.entryWageMonthInr,
    required this.wage5yMonthInr,
    required this.demandTag,
    required this.odds,
    required this.score,
    required this.reasons,
  });

  factory CareerCard.fromJson(Json j) => CareerCard(
        id: j['id'] as String,
        title: j['title'] as String? ?? '',
        titleLocal: j['title_local'] as String? ?? '',
        trainMonths: _int(j['train_months']),
        trainCostInr: _int(j['train_cost_inr']),
        entryWageMonthInr: _int(j['entry_wage_month_inr']),
        wage5yMonthInr: _int(j['wage_5y_month_inr']),
        demandTag: j['demand_tag'] as String? ?? '',
        odds: j['odds'] as String? ?? '',
        score: (j['score'] as num?)?.toDouble() ?? 0,
        reasons: _strings(j['reasons']),
      );

  final String id;
  final String title;
  final String titleLocal;
  final int? trainMonths;
  final int? trainCostInr;
  final int? entryWageMonthInr;
  final int? wage5yMonthInr;
  final String demandTag;
  final String odds;
  final double score;
  final List<String> reasons;

  Json toJson() => {
        'id': id,
        'title': title,
        'title_local': titleLocal,
        'train_months': trainMonths,
        'train_cost_inr': trainCostInr,
        'entry_wage_month_inr': entryWageMonthInr,
        'wage_5y_month_inr': wage5yMonthInr,
        'demand_tag': demandTag,
        'odds': odds,
        'score': score,
        'reasons': reasons,
      };
}

/// GET /careers/recommend.
class Recommendation {
  Recommendation({required this.fits, required this.wildcards});

  factory Recommendation.fromJson(Json j) => Recommendation(
        fits: (j['fits'] as List? ?? const []).map((c) => CareerCard.fromJson(c as Json)).toList(),
        wildcards: (j['wildcards'] as List? ?? const []).map((c) => CareerCard.fromJson(c as Json)).toList(),
      );

  final List<CareerCard> fits;
  final List<CareerCard> wildcards;

  bool get isEmpty => fits.isEmpty && wildcards.isEmpty;

  Json toJson() => {'fits': fits.map((c) => c.toJson()).toList(), 'wildcards': wildcards.map((c) => c.toJson()).toList()};
}

class PlanTask {
  const PlanTask({required this.type, required this.title, required this.provider, required this.url, required this.hours});

  factory PlanTask.fromJson(Json j) => PlanTask(
        type: j['type'] as String? ?? 'course',
        title: j['title'] as String? ?? '',
        provider: j['provider'] as String? ?? '',
        url: j['url'] as String? ?? '',
        hours: _int(j['hours']) ?? 0,
      );

  final String type;
  final String title;
  final String provider;
  final String url;
  final int hours;
}

class PlanMilestone {
  const PlanMilestone({required this.type, required this.name, required this.date});

  factory PlanMilestone.fromJson(Json j) =>
      PlanMilestone(type: j['type'] as String? ?? '', name: j['name'] as String? ?? '', date: _date(j['date']));

  /// "exam_apply_by" or "exam_date".
  final String type;
  final String name;
  final DateTime? date;
}

class PlanWeek {
  const PlanWeek({required this.week, required this.startsOn, required this.tasks, required this.milestones});

  factory PlanWeek.fromJson(Json j) => PlanWeek(
        week: _int(j['week']) ?? 1,
        startsOn: _date(j['starts_on']),
        tasks: (j['tasks'] as List? ?? const []).map((t) => PlanTask.fromJson(t as Json)).toList(),
        milestones: (j['milestones'] as List? ?? const []).map((m) => PlanMilestone.fromJson(m as Json)).toList(),
      );

  final int week;
  final DateTime? startsOn;
  final List<PlanTask> tasks;
  final List<PlanMilestone> milestones;
}

/// POST /plan, GET /plan/me.
class CareerPlan {
  CareerPlan({required this.id, required this.careerId, required this.weeks, required this.raw});

  factory CareerPlan.fromJson(Json j) => CareerPlan(
        id: j['id'] as String,
        careerId: j['career_id'] as String,
        weeks: (j['weeks'] as List? ?? const []).map((w) => PlanWeek.fromJson(w as Json)).toList(),
        raw: j,
      );

  final String id;
  final String careerId;
  final List<PlanWeek> weeks;
  final Json raw;

  /// Index of the week that contains [today] (0 before the plan starts, last after it ends).
  int currentWeekIndex(DateTime today) {
    for (var i = weeks.length - 1; i >= 0; i--) {
      final start = weeks[i].startsOn;
      if (start != null && !today.isBefore(start)) return i;
    }
    return 0;
  }
}

/// POST /future-self/ask. Every sentence is grounded in a catalog record, or the answer is the fallback line.
class FutureSelfAnswer {
  FutureSelfAnswer({required this.sentences, required this.fallback, required this.source});

  factory FutureSelfAnswer.fromJson(Json j) => FutureSelfAnswer(
        sentences: (j['sentences'] as List? ?? const []).map((s) => '${(s as Json)['text']}').toList(),
        fallback: j['fallback'] as bool? ?? false,
        source: j['source'] as String? ?? 'template',
      );

  final List<String> sentences;
  final bool fallback;
  final String source;

  String get text => sentences.join(' ');
}

// ---------------------------------------------------------------- eligibility

/// POST /eligibility/check.
class EligibilityCheck {
  EligibilityCheck({required this.results, required this.factsUsed});

  factory EligibilityCheck.fromJson(Json j) => EligibilityCheck(
        results: (j['results'] as List? ?? const []).map((r) => SchemeResult.fromJson(r as Json)).toList(),
        factsUsed: _obj(j['facts_used']),
      );

  final List<SchemeResult> results;
  final Json factsUsed;

  Iterable<SchemeResult> withResult(String r) => results.where((s) => s.result == r);
}

class ApplicationInfo {
  ApplicationInfo({required this.id, required this.targetType, required this.targetId, required this.status});

  factory ApplicationInfo.fromJson(Json j) => ApplicationInfo(
        id: j['id'] as String,
        targetType: j['target_type'] as String,
        targetId: j['target_id'] as String,
        status: j['status'] as String? ?? 'submitted',
      );

  final String id;
  final String targetType;
  final String targetId;
  final String status;
}

// ---------------------------------------------------------------- credentials and wallet

class Credential {
  Credential({
    required this.id,
    required this.vc,
    required this.signature,
    required this.issuedAt,
    required this.verifyUrl,
  });

  factory Credential.fromJson(Json j) => Credential(
        id: j['id'] as String,
        vc: _obj(j['vc']),
        signature: j['signature'] as String? ?? '',
        issuedAt: _date(j['issued_at']),
        verifyUrl: j['verify_url'] as String? ?? '',
      );

  final String id;
  final Json vc;
  final String signature;
  final DateTime? issuedAt;
  final String verifyUrl;

  Json get _skill => _obj(_obj(vc['credentialSubject'])['skill']);
  String get skillId => _skill['id'] as String? ?? '';
  String get skillName => _skill['name'] as String? ?? skillId;
  String get issuer => vc['issuer'] is Map ? '${(vc['issuer'] as Map)['name'] ?? ''}' : '${vc['issuer'] ?? ''}';
  Json get evidence => _obj(vc['evidence']);
}

class WalletEntry {
  WalletEntry({
    required this.id,
    required this.amountInr,
    required this.kind,
    required this.ref,
    required this.note,
    required this.createdAt,
  });

  factory WalletEntry.fromJson(Json j) => WalletEntry(
        id: j['id'] as String,
        amountInr: _int(j['amount_inr']) ?? 0,
        kind: j['kind'] as String? ?? '',
        ref: j['ref'] as String? ?? '',
        note: j['note'] as String? ?? '',
        createdAt: _date(j['created_at']),
      );

  final String id;
  final int amountInr;

  /// "credit" (learning credits, minors), "earning" or "payout".
  final String kind;
  final String ref;
  final String note;
  final DateTime? createdAt;
}

/// GET /wallet.
class Wallet {
  Wallet({
    required this.isMinor,
    required this.creditsInr,
    required this.earningsInr,
    required this.paidOutInr,
    required this.payableInr,
    required this.entries,
  });

  factory Wallet.fromJson(Json j) => Wallet(
        isMinor: j['is_minor'] as bool? ?? true,
        creditsInr: _int(j['credits_inr']) ?? 0,
        earningsInr: _int(j['earnings_inr']) ?? 0,
        paidOutInr: _int(j['paid_out_inr']) ?? 0,
        payableInr: _int(j['payable_inr']) ?? 0,
        entries: (j['entries'] as List? ?? const []).map((e) => WalletEntry.fromJson(e as Json)).toList(),
      );

  final bool isMinor;
  final int creditsInr;
  final int earningsInr;
  final int paidOutInr;
  final int payableInr;
  final List<WalletEntry> entries;

  /// Everything the student has been paid or credited for their work.
  int get totalInr => creditsInr + earningsInr;
}

// ---------------------------------------------------------------- teacher

/// GET /teacher/class.
class StudentRow {
  StudentRow({
    required this.id,
    required this.name,
    required this.grade,
    required this.section,
    required this.hasProfile,
    required this.skillsCount,
    required this.approvedMissions,
    required this.pendingAttempts,
  });

  factory StudentRow.fromJson(Json j) => StudentRow(
        id: j['id'] as String,
        name: j['name'] as String? ?? '',
        grade: _int(j['grade']) ?? 0,
        section: j['section'] as String? ?? '',
        hasProfile: j['has_profile'] as bool? ?? false,
        skillsCount: _int(j['skills_count']) ?? 0,
        approvedMissions: _int(j['approved_missions']) ?? 0,
        pendingAttempts: _int(j['pending_attempts']) ?? 0,
      );

  final String id;
  final String name;
  final int grade;
  final String section;
  final bool hasProfile;
  final int skillsCount;
  final int approvedMissions;
  final int pendingAttempts;
}

/// POST /attempts/{id}/approve.
class ReviewOutcome {
  ReviewOutcome({required this.attempt, required this.credentialIssued, required this.paidInr});

  factory ReviewOutcome.fromJson(Json j) => ReviewOutcome(
        attempt: Attempt.fromJson(_obj(j['attempt'])),
        credentialIssued: j['credential'] != null,
        paidInr: _int(_obj(j['wallet_entry'])['amount_inr']) ?? 0,
      );

  final Attempt attempt;
  final bool credentialIssued;
  final int paidInr;
}

// ---------------------------------------------------------------- uploads and sync

/// POST /uploads/sign.
class SignedUpload {
  SignedUpload({required this.key, required this.uploadUrl, required this.method, required this.headers});

  factory SignedUpload.fromJson(Json j) => SignedUpload(
        key: j['key'] as String,
        uploadUrl: j['upload_url'] as String,
        method: j['method'] as String? ?? 'PUT',
        headers: _obj(j['headers']).map((k, v) => MapEntry(k, '$v')),
      );

  final String key;
  final String uploadUrl;
  final String method;
  final Map<String, String> headers;
}

/// POST /sync/events.
class SyncResult {
  SyncResult({required this.accepted, required this.duplicates, required this.rejected});

  factory SyncResult.fromJson(Json j) => SyncResult(
        accepted: _strings(j['accepted']),
        duplicates: _strings(j['duplicates']),
        rejected: {for (final r in (j['rejected'] as List? ?? const [])) '${(r as Json)['id']}': '${r['error']}'},
      );

  final List<String> accepted;
  final List<String> duplicates;

  /// Event id to error message.
  final Map<String, String> rejected;
}
