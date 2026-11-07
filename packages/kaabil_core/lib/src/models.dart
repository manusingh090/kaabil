/// Typed models for the Kaabil API (infra/openapi.yaml). Pure Dart: shared by the app and the partner portal.
library;

typedef Json = Map<String, dynamic>;

DateTime? _date(Object? v) => v == null ? null : DateTime.tryParse(v as String);
List<String> _strings(Object? v) => (v as List? ?? const []).map((e) => '$e').toList();
int? _int(Object? v) => v == null ? null : (v as num).toInt();

/// Server capability names (app.core.roles.Cap). The portal builds its menu from these.
abstract final class Caps {
  static const postMissions = 'post_missions';
  static const missionTemplates = 'mission_templates';
  static const postListings = 'post_listings';
  static const schemeChecker = 'scheme_checker';
  static const outreachCamp = 'outreach_camp';
  static const talentPool = 'talent_pool';
  static const verifyCredentials = 'verify_credentials';
  static const catalog = 'catalog';
  static const suggestFix = 'suggest_fix';
  static const districtStats = 'district_stats';
  static const reviewChanges = 'review_changes';
  static const adminTools = 'admin_tools';
}

class UserInfo {
  UserInfo({
    required this.id,
    required this.role,
    required this.name,
    required this.lang,
    this.district,
    this.partnerType,
    this.capabilities = const {},
  });

  factory UserInfo.fromJson(Json j) => UserInfo(
        id: j['id'] as String,
        role: j['role'] as String,
        name: j['name'] as String? ?? '',
        lang: j['lang'] as String? ?? 'hi',
        district: j['district'] as String?,
        partnerType: j['partner_type'] as String?,
        capabilities: _strings(j['capabilities']).toSet(),
      );

  final String id;
  final String role;
  final String name;
  final String lang;
  final String? district;

  /// "panchayat", "ngo" or "employer" for partners; null otherwise.
  final String? partnerType;
  final Set<String> capabilities;

  bool get isAdmin => role == 'admin';
  bool get isPartner => role == 'partner';
  bool can(String capability) => capabilities.contains(capability);

  /// Human label for the account type.
  String get kindLabel => switch ((role, partnerType)) {
        ('admin', _) => 'District admin',
        (_, 'panchayat') => 'Gram Panchayat',
        (_, 'ngo') => 'NGO',
        (_, 'employer') => 'Employer',
        ('partner', _) => 'Partner',
        _ => role,
      };

  Json toJson() => {
        'id': id,
        'role': role,
        'name': name,
        'lang': lang,
        'district': district,
        'partner_type': partnerType,
        'capabilities': capabilities.toList(),
      };
}

class MissionTemplate {
  MissionTemplate({required this.id, required this.title, required this.description, required this.steps,
      required this.skillId, required this.payInr});

  factory MissionTemplate.fromJson(Json j) => MissionTemplate(
        id: j['id'] as String,
        title: j['title'] as String,
        description: j['description'] as String? ?? '',
        steps: _strings(j['steps']),
        skillId: j['skill_id'] as String?,
        payInr: _int(j['pay_inr']) ?? 0,
      );

  final String id;
  final String title;
  final String description;
  final List<String> steps;
  final String? skillId;
  final int payInr;
}

class TalentSkill {
  TalentSkill({required this.skillId, required this.name, required this.verified, required this.declared});

  factory TalentSkill.fromJson(Json j) => TalentSkill(
        skillId: j['skill_id'] as String,
        name: j['name'] as String,
        verified: _int(j['verified_credentials']),
        declared: _int(j['students_with_skill']),
      );

  final String skillId;
  final String name;

  /// Null means "fewer than 3" (hidden for privacy).
  final int? verified;
  final int? declared;
}

class TalentPool {
  TalentPool({required this.district, required this.students, required this.verifiedStudents, required this.skills,
      required this.note});

  factory TalentPool.fromJson(Json j) => TalentPool(
        district: j['district'] as String?,
        students: _int(j['students']) ?? 0,
        verifiedStudents: _int(j['verified_students']),
        skills: (j['skills'] as List? ?? const []).map((s) => TalentSkill.fromJson(s as Json)).toList(),
        note: j['note'] as String? ?? '',
      );

  final String? district;
  final int students;
  final int? verifiedStudents;
  final List<TalentSkill> skills;
  final String note;
}

class AuthResult {
  AuthResult({required this.token, required this.user, required this.isNew});

  factory AuthResult.fromJson(Json j) => AuthResult(
        token: j['access_token'] as String,
        user: UserInfo.fromJson(j['user'] as Json),
        isNew: j['is_new'] as bool? ?? false,
      );

  final String token;
  final UserInfo user;
  final bool isNew;
}

class Skill {
  Skill({required this.id, required this.nameEn, required this.nameHi});

  factory Skill.fromJson(Json j) =>
      Skill(id: j['id'] as String, nameEn: j['name_en'] as String, nameHi: j['name_hi'] as String? ?? '');

  final String id;
  final String nameEn;
  final String nameHi;
}

class Mission {
  Mission({
    required this.id,
    required this.postedBy,
    required this.title,
    required this.description,
    required this.steps,
    required this.skillId,
    required this.payInr,
    required this.district,
    required this.status,
    required this.createdAt,
    this.attempts,
    this.approved,
  });

  factory Mission.fromJson(Json j) => Mission(
        id: j['id'] as String,
        postedBy: j['posted_by'] as String,
        title: j['title'] as String,
        description: j['description'] as String? ?? '',
        steps: _strings(j['steps']),
        skillId: j['skill_id'] as String?,
        payInr: _int(j['pay_inr']) ?? 0,
        district: j['district'] as String? ?? '',
        status: j['status'] as String? ?? 'open',
        createdAt: _date(j['created_at']),
        attempts: _int(j['attempts']),
        approved: _int(j['approved']),
      );

  final String id;
  final String postedBy;
  final String title;
  final String description;
  final List<String> steps;
  final String? skillId;
  final int payInr;
  final String district;
  final String status;
  final DateTime? createdAt;

  /// Only on partner dashboards (GET /partner/missions).
  final int? attempts;
  final int? approved;
}

class MissionDraft {
  MissionDraft({
    required this.title,
    required this.district,
    this.description = '',
    this.steps = const [],
    this.skillId,
    this.payInr = 0,
  });

  final String title;
  final String district;
  final String description;
  final List<String> steps;
  final String? skillId;
  final int payInr;

  Json toJson() => {
        'title': title,
        'district': district,
        'description': description,
        'steps': steps,
        'skill_id': skillId,
        'pay_inr': payInr,
      };
}

class Attempt {
  Attempt({
    required this.id,
    required this.userId,
    this.missionId = '',
    this.photoKeys = const [],
    required this.photoCount,
    required this.hasAudio,
    required this.transcript,
    required this.aiCheck,
    required this.teacherStatus,
    required this.reviewNote,
    required this.createdAt,
  });

  factory Attempt.fromJson(Json j) => Attempt(
        id: j['id'] as String,
        userId: j['user_id'] as String,
        missionId: j['mission_id'] as String? ?? '',
        photoKeys: _strings(j['photo_keys']),
        photoCount: (j['photo_keys'] as List? ?? const []).length,
        hasAudio: j['audio_key'] != null,
        transcript: j['transcript'] as String? ?? '',
        aiCheck: (j['ai_check'] as Json?) ?? const {},
        teacherStatus: j['teacher_status'] as String? ?? 'pending',
        reviewNote: j['review_note'] as String? ?? '',
        createdAt: _date(j['created_at']),
      );

  final String id;
  final String userId;
  final String missionId;
  final List<String> photoKeys;
  final int photoCount;
  final bool hasAudio;
  final String transcript;
  final Json aiCheck;
  final String teacherStatus;
  final String reviewNote;
  final DateTime? createdAt;

  String get checkStatus => aiCheck['status'] as String? ?? 'unknown';
}

class Listing {
  Listing({
    required this.id,
    required this.partnerId,
    required this.type,
    required this.title,
    required this.description,
    required this.district,
    required this.stipendInr,
    required this.rule,
    required this.sourceUrl,
    required this.status,
    required this.createdAt,
    this.applications,
  });

  factory Listing.fromJson(Json j) => Listing(
        id: j['id'] as String,
        partnerId: j['partner_id'] as String,
        type: j['type'] as String,
        title: j['title'] as String,
        description: j['description'] as String? ?? '',
        district: j['district'] as String? ?? '',
        stipendInr: _int(j['stipend_inr']),
        rule: j['rule'] as Json?,
        sourceUrl: j['source_url'] as String? ?? '',
        status: j['status'] as String? ?? 'open',
        createdAt: _date(j['created_at']),
        applications: _int(j['applications']),
      );

  final String id;
  final String partnerId;
  final String type;
  final String title;
  final String description;
  final String district;
  final int? stipendInr;
  final Json? rule;
  final String sourceUrl;
  final String status;
  final DateTime? createdAt;

  /// Only on partner dashboards (GET /partner/listings).
  final int? applications;
}

class ListingDraft {
  ListingDraft({
    required this.type,
    required this.title,
    required this.district,
    this.description = '',
    this.stipendInr,
    this.rule,
    this.sourceUrl = '',
  });

  final String type;
  final String title;
  final String district;
  final String description;
  final int? stipendInr;
  final Json? rule;
  final String sourceUrl;

  Json toJson() => {
        'type': type,
        'title': title,
        'district': district,
        'description': description,
        'stipend_inr': stipendInr,
        'rule': rule,
        'source_url': sourceUrl,
      };
}

class Application {
  Application({required this.id, required this.userId, required this.status, required this.createdAt});

  factory Application.fromJson(Json j) => Application(
        id: j['id'] as String,
        userId: j['user_id'] as String,
        status: j['status'] as String? ?? 'submitted',
        createdAt: _date(j['created_at']),
      );

  final String id;
  final String userId;
  final String status;
  final DateTime? createdAt;
}

class Career {
  Career({
    required this.id,
    required this.titleEn,
    required this.titleHi,
    required this.nsqfLevel,
    required this.trainMonths,
    required this.trainCostInr,
    required this.entryWageMonthInr,
    required this.wage5yMonthInr,
    required this.demandTag,
    required this.needsMigration,
    required this.sourceUrl,
  });

  factory Career.fromJson(Json j) => Career(
        id: j['id'] as String,
        titleEn: j['title_en'] as String,
        titleHi: j['title_hi'] as String? ?? '',
        nsqfLevel: _int(j['nsqf_level']),
        trainMonths: _int(j['train_months']),
        trainCostInr: _int(j['train_cost_inr']),
        entryWageMonthInr: _int(j['entry_wage_month_inr']),
        wage5yMonthInr: _int(j['wage_5y_month_inr']),
        demandTag: j['demand_tag'] as String? ?? 'medium',
        needsMigration: j['needs_migration'] as bool? ?? false,
        sourceUrl: j['source_url'] as String? ?? '',
      );

  final String id;
  final String titleEn;
  final String titleHi;
  final int? nsqfLevel;
  final int? trainMonths;
  final int? trainCostInr;
  final int? entryWageMonthInr;
  final int? wage5yMonthInr;
  final String demandTag;
  final bool needsMigration;
  final String sourceUrl;
}

class SchemeSummary {
  SchemeSummary({
    required this.id,
    required this.name,
    required this.benefitInr,
    required this.deadline,
    required this.documents,
    required this.applyUrl,
    required this.sourceUrl,
    required this.lastChecked,
  });

  factory SchemeSummary.fromJson(Json j) => SchemeSummary(
        id: j['id'] as String,
        name: j['name'] as String,
        benefitInr: _int(j['benefit_inr']) ?? 0,
        deadline: _date(j['deadline']),
        documents: _strings(j['documents']),
        applyUrl: j['apply_url'] as String? ?? '',
        sourceUrl: j['source_url'] as String? ?? '',
        lastChecked: _date(j['last_checked']),
      );

  final String id;
  final String name;
  final int benefitInr;
  final DateTime? deadline;
  final List<String> documents;
  final String applyUrl;
  final String sourceUrl;
  final DateTime? lastChecked;
}

class Reason {
  Reason({required this.text, required this.result});

  factory Reason.fromJson(Json j) => Reason(text: j['text'] as String, result: j['result'] as String);

  final String text;

  /// "true", "false" or "unknown".
  final String result;
}

class SchemeResult {
  SchemeResult({
    required this.schemeId,
    required this.name,
    required this.benefitInr,
    required this.result,
    required this.askFact,
    required this.missingFacts,
    required this.reasons,
    required this.documents,
    required this.deadline,
    required this.applyUrl,
    required this.sourceUrl,
  });

  factory SchemeResult.fromJson(Json j) => SchemeResult(
        schemeId: j['scheme_id'] as String,
        name: j['name'] as String,
        benefitInr: _int(j['benefit_inr']) ?? 0,
        result: j['result'] as String,
        askFact: j['ask_fact'] as String?,
        missingFacts: _strings(j['missing_facts']),
        reasons: (j['reasons'] as List? ?? const []).map((r) => Reason.fromJson(r as Json)).toList(),
        documents: _strings(j['documents']),
        deadline: _date(j['deadline']),
        applyUrl: j['apply_url'] as String? ?? '',
        sourceUrl: j['source_url'] as String? ?? '',
      );

  final String schemeId;
  final String name;
  final int benefitInr;

  /// "eligible", "maybe" or "no".
  final String result;
  final String? askFact;
  final List<String> missingFacts;
  final List<Reason> reasons;
  final List<String> documents;
  final DateTime? deadline;
  final String applyUrl;
  final String sourceUrl;
}

class VerifyResult {
  VerifyResult({required this.valid, required this.credentialId, required this.issuer, required this.reason});

  factory VerifyResult.fromJson(Json j) => VerifyResult(
        valid: j['valid'] as bool,
        credentialId: j['credential_id'] as String?,
        issuer: j['issuer'] as String? ?? '',
        reason: j['reason'] as String? ?? '',
      );

  final bool valid;
  final String? credentialId;
  final String issuer;
  final String reason;
}

class ModuleSummary {
  ModuleSummary({
    required this.id,
    required this.title,
    required this.lang,
    required this.priceInr,
    required this.status,
    required this.locked,
    required this.lessonCount,
  });

  factory ModuleSummary.fromJson(Json j) => ModuleSummary(
        id: j['id'] as String,
        title: j['title'] as String,
        lang: j['lang'] as String? ?? 'hi',
        priceInr: _int(j['price_inr']) ?? 0,
        status: j['status'] as String? ?? 'draft',
        locked: j['locked'] as bool? ?? true,
        lessonCount: (j['lessons'] as List? ?? const []).length,
      );

  final String id;
  final String title;
  final String lang;
  final int priceInr;
  final String status;
  final bool locked;
  final int lessonCount;
}

class DistrictStats {
  DistrictStats(this.values);

  factory DistrictStats.fromJson(Json j) => DistrictStats({for (final e in j.entries) e.key: _int(e.value) ?? 0});

  final Map<String, int> values;

  int operator [](String key) => values[key] ?? 0;
}

class ChangeRequest {
  ChangeRequest({
    required this.id,
    required this.targetTable,
    required this.targetId,
    required this.payload,
    required this.reason,
    required this.status,
    required this.reviewNote,
    required this.createdAt,
  });

  factory ChangeRequest.fromJson(Json j) => ChangeRequest(
        id: j['id'] as String,
        targetTable: j['target_table'] as String,
        targetId: j['target_id'] as String,
        payload: j['payload'] as Json? ?? const {},
        reason: j['reason'] as String? ?? '',
        status: j['status'] as String? ?? 'pending',
        reviewNote: j['review_note'] as String? ?? '',
        createdAt: _date(j['created_at']),
      );

  final String id;
  final String targetTable;
  final String targetId;
  final Json payload;
  final String reason;
  final String status;
  final String reviewNote;
  final DateTime? createdAt;
}

class School {
  School({required this.id, required this.name, required this.district});

  factory School.fromJson(Json j) =>
      School(id: j['id'] as String, name: j['name'] as String, district: j['district'] as String? ?? '');

  final String id;
  final String name;
  final String district;
}

class ReminderRun {
  ReminderRun({required this.sent, required this.skipped});

  factory ReminderRun.fromJson(Json j) => ReminderRun(sent: _int(j['sent']) ?? 0, skipped: _int(j['skipped']) ?? 0);

  final int sent;
  final int skipped;
}
