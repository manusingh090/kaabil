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
