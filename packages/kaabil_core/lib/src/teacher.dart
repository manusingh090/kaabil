/// Models for the teacher view (server/openapi.json, tag "teacher"): the teacher's classes,
/// profiles waiting for the teacher's check, and alerts about the teacher's own students.
library;

import 'models.dart' show Json;
import 'profile.dart';

DateTime? _date(Object? v) => v is String ? DateTime.tryParse(v) : null;

/// One teacher's class. Students join it with [joinCode].
class ClassData {
  ClassData({
    required this.id,
    required this.name,
    required this.institution,
    required this.joinCode,
    required this.studentCount,
  });

  factory ClassData.fromJson(Json j) => ClassData(
        id: j['id'] as String,
        name: (j['name'] as String?) ?? '',
        institution: (j['institution'] as String?) ?? '',
        joinCode: (j['join_code'] as String?) ?? '',
        studentCount: (j['student_count'] as int?) ?? 0,
      );

  final String id;
  final String name;
  final String institution;
  final String joinCode;
  final int studentCount;
}

/// A student's profile as their teacher sees it. [status] is waiting_teacher, verified or changes_requested.
class ProfileReviewData {
  ProfileReviewData({
    required this.studentId,
    required this.name,
    required this.className,
    required this.fields,
    required this.studies,
    required this.status,
    this.card,
    this.teacherNote,
    this.updatedAt,
  });

  factory ProfileReviewData.fromJson(Json j) => ProfileReviewData(
        studentId: j['student_id'] as String,
        name: (j['name'] as String?) ?? '',
        className: (j['class_name'] as String?) ?? '',
        fields: ProfileFields.fromJson((j['fields'] as Json?) ?? const {}),
        studies: j['studies'] is Json ? Studies.fromJson(j['studies'] as Json) : const Studies(),
        status: (j['status'] as String?) ?? 'waiting_teacher',
        card: j['card'] is Json ? KaabilCardData.fromJson(j['card'] as Json) : null,
        teacherNote: j['teacher_note'] as String?,
        updatedAt: _date(j['updated_at']),
      );

  final String studentId;
  final String name;
  final String className;
  final ProfileFields fields;
  final Studies studies;
  final String status;
  final KaabilCardData? card;
  final String? teacherNote;
  final DateTime? updatedAt;
}

/// Something a teacher should look at. [kind] is distress, profile_to_verify or eligibility_check.
class AlertData {
  AlertData({
    required this.id,
    required this.kind,
    required this.studentId,
    required this.studentName,
    required this.detail,
    this.createdAt,
  });

  factory AlertData.fromJson(Json j) => AlertData(
        id: j['id'] as String,
        kind: (j['kind'] as String?) ?? '',
        studentId: (j['student_id'] as String?) ?? '',
        studentName: (j['student_name'] as String?) ?? '',
        detail: (j['detail'] as String?) ?? '',
        createdAt: _date(j['created_at']),
      );

  final String id;
  final String kind;
  final String studentId;
  final String studentName;
  final String detail;
  final DateTime? createdAt;
}

/// One student in the teacher's classes (`GET /teacher/students`). [knowMe] is not_started, draft,
/// waiting_teacher, verified or changes_requested. Never private answers: only statuses and counts.
class ClassStudentData {
  ClassStudentData({
    required this.studentId,
    required this.name,
    required this.phoneLast4,
    required this.classId,
    required this.className,
    required this.studies,
    this.studiesLabel,
    this.place,
    required this.knowMe,
    this.pathCount = 0,
    this.topPaths = const [],
    this.eligible,
    this.notSure,
    this.notEligible,
    this.openAlerts = 0,
    this.signedUpAt,
  });

  factory ClassStudentData.fromJson(Json j) {
    final money = j['money'] as Json?;
    return ClassStudentData(
      studentId: j['student_id'] as String,
      name: (j['name'] as String?) ?? '',
      phoneLast4: (j['phone_last4'] as String?) ?? '',
      classId: (j['class_id'] as String?) ?? '',
      className: (j['class_name'] as String?) ?? '',
      studies: j['studies'] is Json ? Studies.fromJson(j['studies'] as Json) : const Studies(),
      studiesLabel: j['studies_label'] as String?,
      place: j['place'] as String?,
      knowMe: (j['know_me'] as String?) ?? 'not_started',
      pathCount: (j['path_count'] as int?) ?? 0,
      topPaths: [for (final t in (j['top_paths'] as List? ?? const [])) t as String],
      eligible: money?['eligible'] as int?,
      notSure: money?['not_sure'] as int?,
      notEligible: money?['not_eligible'] as int?,
      openAlerts: (j['open_alerts'] as int?) ?? 0,
      signedUpAt: _date(j['signed_up_at']),
    );
  }

  final String studentId;
  final String name;
  final String phoneLast4;
  final String classId;
  final String className;
  final Studies studies;

  /// "B.Com, year 2" and "Satara, Maharashtra", as on the Kaabil Card; null when not known.
  final String? studiesLabel;
  final String? place;
  final String knowMe;
  final int pathCount;
  final List<String> topPaths;

  /// Scholarship counts from the latest Find money check; null before the first check.
  final int? eligible;
  final int? notSure;
  final int? notEligible;
  final int openAlerts;
  final DateTime? signedUpAt;

  bool get moneyChecked => eligible != null;
}

/// A path title in a student's plan, for the teacher.
class PathBriefData {
  const PathBriefData({required this.careerId, required this.title, required this.fit});

  final String careerId;
  final String title;

  /// strong, good or possible.
  final String fit;
}

/// A scholarship's status for the teacher (no reasons: they can reveal private answers).
class SchemeBriefData {
  const SchemeBriefData(
      {required this.schemeId, required this.shortName, required this.status, this.needsTeacherCheck = false});

  final String schemeId;
  final String shortName;

  /// eligible, not_eligible or not_sure.
  final String status;
  final bool needsTeacherCheck;
}

/// One student in full for the teacher (`GET /teacher/students/{id}`).
class ClassStudentDetail {
  ClassStudentDetail({
    required this.summary,
    this.fields,
    this.card,
    this.teacherNote,
    this.verifiedAt,
    this.paths = const [],
    this.planMadeAt,
    this.schemes = const [],
    this.moneyCheckedAt,
    this.alerts = const [],
  });

  factory ClassStudentDetail.fromJson(Json j) => ClassStudentDetail(
        summary: ClassStudentData.fromJson(j),
        fields: j['fields'] is Json ? ProfileFields.fromJson(j['fields'] as Json) : null,
        card: j['card'] is Json ? KaabilCardData.fromJson(j['card'] as Json) : null,
        teacherNote: j['teacher_note'] as String?,
        verifiedAt: _date(j['verified_at']),
        paths: [
          for (final p in (j['paths'] as List? ?? const []))
            PathBriefData(
              careerId: ((p as Json)['career_id'] as String?) ?? '',
              title: (p['title'] as String?) ?? '',
              fit: (p['fit'] as String?) ?? 'possible',
            ),
        ],
        planMadeAt: _date(j['plan_made_at']),
        schemes: [
          for (final s in (j['schemes'] as List? ?? const []))
            SchemeBriefData(
              schemeId: ((s as Json)['scheme_id'] as String?) ?? '',
              shortName: (s['short_name'] as String?) ?? '',
              status: (s['status'] as String?) ?? 'not_sure',
              needsTeacherCheck: (s['needs_teacher_check'] as bool?) ?? false,
            ),
        ],
        moneyCheckedAt: _date(j['money_checked_at']),
        alerts: [for (final a in (j['alerts'] as List? ?? const [])) AlertData.fromJson(a as Json)],
      );

  final ClassStudentData summary;

  /// The five Know me fields; null before Know me.
  final ProfileFields? fields;
  final KaabilCardData? card;
  final String? teacherNote;
  final DateTime? verifiedAt;
  final List<PathBriefData> paths;
  final DateTime? planMadeAt;
  final List<SchemeBriefData> schemes;
  final DateTime? moneyCheckedAt;
  final List<AlertData> alerts;
}
