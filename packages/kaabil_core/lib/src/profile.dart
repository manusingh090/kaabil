/// Models for the new backend's student profile slice (server/openapi.json):
/// login, /me, /chat/turn, /profile/me and /cards/{code}. Field names follow the server's JSON.
library;

import 'dart:math';

import 'career.dart';
import 'models.dart' show Json;
import 'money.dart';
import 'village_missions.dart' show SkillProofData;

final _random = Random.secure();

/// A fresh id for one chat message, made on the phone. Sending the same id again (offline-queue retry)
/// returns the stored reply instead of asking the next question twice.
String newMessageId() => List.generate(32, (_) => _random.nextInt(16).toRadixString(16)).join();

List<String> _strings(Object? v) => v is List ? v.map((e) => '$e').toList() : const [];

DateTime? _date(Object? v) => v is String ? DateTime.tryParse(v) : null;

/// The logged-in account (`GET /me`). The role decides which screens the app shows.
class Me {
  Me({
    required this.id,
    required this.role,
    required this.name,
    required this.lang,
    required this.phoneLast4,
    required this.isMinor,
    this.partnerType,
    this.consentAt,
    this.className,
    this.institution,
  });

  factory Me.fromJson(Json j) => Me(
        id: j['id'] as String,
        role: j['role'] as String,
        partnerType: j['partner_type'] as String?,
        name: (j['name'] as String?) ?? '',
        lang: (j['lang'] as String?) ?? 'hi',
        phoneLast4: (j['phone_last4'] as String?) ?? '',
        isMinor: (j['is_minor'] as bool?) ?? true,
        consentAt: _date(j['consent_at']),
        className: (j['school_class'] as Json?)?['name'] as String?,
        institution: (j['school_class'] as Json?)?['institution'] as String?,
      );

  final String id;
  final String role;
  final String? partnerType;
  final String name;
  final String lang;
  final String phoneLast4;
  final bool isMinor;
  final DateTime? consentAt;

  /// Students: the class they joined with their teacher's code, or null before joining.
  final String? className;
  final String? institution;

  bool get isStudent => role == 'student';
  bool get isTeacher => role == 'teacher';
  bool get isEmployer => role == 'partner' && partnerType == 'employer';
  bool get inClass => className != null;
}

/// `POST /auth/verify`: the token to send with every later call, and who logged in.
class LoginResult {
  LoginResult({required this.token, required this.expiresAt, required this.user, required this.isNew});

  factory LoginResult.fromJson(Json j) => LoginResult(
        token: j['access_token'] as String,
        expiresAt: _date(j['expires_at']) ?? DateTime.now().add(const Duration(hours: 72)),
        user: Me.fromJson(j['user'] as Json),
        isNew: (j['is_new'] as bool?) ?? false,
      );

  final String token;
  final DateTime expiresAt;
  final Me user;
  final bool isNew;
}

/// The five things the "Know me" interview learns, in simple English.
class ProfileFields {
  const ProfileFields({
    this.dailyLife,
    this.interests = const [],
    this.skills = const [],
    this.goals = const [],
    this.proudMoment,
  });

  factory ProfileFields.fromJson(Json j) => ProfileFields(
        dailyLife: j['daily_life'] as String?,
        interests: _strings(j['interests']),
        skills: _strings(j['skills']),
        goals: _strings(j['goals']),
        proudMoment: j['proud_moment'] as String?,
      );

  final String? dailyLife;
  final List<String> interests;
  final List<String> skills;
  final List<String> goals;
  final String? proudMoment;

  Json toJson() => {
        'daily_life': (dailyLife?.trim().isEmpty ?? true) ? null : dailyLife!.trim(),
        'interests': interests,
        'skills': skills,
        'goals': goals,
        'proud_moment': (proudMoment?.trim().isEmpty ?? true) ? null : proudMoment!.trim(),
      };
}

/// Class or course and place. Asked first in "Know me", editable on the profile.
/// [courseLevel] is school, iti, diploma, ug (graduation) or pg (post-graduation).
class Studies {
  const Studies({this.courseLevel, this.classLevel, this.courseName, this.yearOfStudy, this.district, this.state});

  factory Studies.fromJson(Json j) => Studies(
        courseLevel: j['course_level'] as String?,
        classLevel: j['class_level'] as int?,
        courseName: j['course_name'] as String?,
        yearOfStudy: j['year_of_study'] as int?,
        district: j['district'] as String?,
        state: j['state'] as String?,
      );

  static const levels = ['school', 'iti', 'diploma', 'ug', 'pg'];

  final String? courseLevel;
  final int? classLevel;
  final String? courseName;
  final int? yearOfStudy;
  final String? district;
  final String? state;

  bool get isEmpty => [courseLevel, classLevel, courseName, yearOfStudy, district, state].every((v) => v == null);

  static String? _text(String? v) => (v?.trim().isEmpty ?? true) ? null : v!.trim();

  /// School keeps the class only; a course keeps its name and year.
  Json toJson() {
    final school = courseLevel == 'school';
    return {
      'course_level': courseLevel,
      'class_level': school ? classLevel : null,
      'course_name': school ? null : _text(courseName),
      'year_of_study': school ? null : yearOfStudy,
      'district': _text(district),
      'state': _text(state),
    };
  }
}

/// The shareable Kaabil Card. [verified] is false until the student's teacher checks it.
class KaabilCardData {
  KaabilCardData({
    required this.firstName,
    this.lang = 'en',
    this.studies,
    this.place,
    required this.strengths,
    required this.interests,
    required this.goals,
    this.proudMoment,
    this.verified = false,
    this.verifiedOn,
    this.shareCode,
  });

  factory KaabilCardData.fromJson(Json j) => KaabilCardData(
        firstName: (j['first_name'] as String?) ?? '',
        lang: (j['lang'] as String?) ?? 'en',
        studies: j['studies'] as String?,
        place: j['place'] as String?,
        strengths: _strings(j['strengths']),
        interests: _strings(j['interests']),
        goals: _strings(j['goals']),
        proudMoment: j['proud_moment'] as String?,
        verified: (j['verified'] as bool?) ?? false,
        verifiedOn: _date(j['verified_on']),
        shareCode: j['share_code'] as String?,
      );

  final String firstName;

  /// Language of the card's words: the server translates it into the asked language, or keeps English
  /// when translation is unavailable.
  final String lang;

  /// "B.Com, year 2" or "Class 10", in English.
  final String? studies;

  /// "Satara, Maharashtra".
  final String? place;
  final List<String> strengths;
  final List<String> interests;
  final List<String> goals;
  final String? proudMoment;
  final bool verified;
  final DateTime? verifiedOn;
  final String? shareCode;
}

/// `GET /profile/me`. [status] is waiting_teacher, verified or changes_requested.
class ProfileData {
  ProfileData({
    required this.studentId,
    required this.fields,
    this.studies = const Studies(),
    required this.status,
    this.card,
    this.teacherNote,
    this.updatedAt,
    this.proofs = const [],
  });

  factory ProfileData.fromJson(Json j) => ProfileData(
        studentId: j['student_id'] as String,
        fields: ProfileFields.fromJson((j['fields'] as Json?) ?? const {}),
        studies: j['studies'] is Json ? Studies.fromJson(j['studies'] as Json) : const Studies(),
        status: (j['status'] as String?) ?? 'draft',
        card: j['card'] is Json ? KaabilCardData.fromJson(j['card'] as Json) : null,
        teacherNote: j['teacher_note'] as String?,
        updatedAt: _date(j['updated_at']),
        proofs: ((j['proofs'] as List?) ?? const []).cast<Json>().map(SkillProofData.fromJson).toList(),
      );

  final String studentId;
  final ProfileFields fields;
  final Studies studies;
  final String status;
  final KaabilCardData? card;
  final String? teacherNote;
  final DateTime? updatedAt;

  /// Teacher-signed Proofs of Skill from Village Missions, oldest first.
  final List<SkillProofData> proofs;

  bool get verified => status == 'verified';
}

/// One reply from `POST /chat/turn`.
///
/// [stage] tells the app what to show: interview (question + mic), readback (summary with
/// Yes / Change), saved (the card), choose ([buttons]), alert (calm message, no more questions).
/// A tap answer offered with a question (Find money). Send [id] back as `choice`.
class ChoiceData {
  const ChoiceData({required this.id, required this.label});

  factory ChoiceData.fromJson(Json j) => ChoiceData(id: j['id'] as String, label: (j['label'] as String?) ?? '');

  final String id;

  /// In the student's language.
  final String label;
}

class ChatTurn {
  ChatTurn({
    required this.messageId,
    required this.threadId,
    required this.stage,
    required this.replyText,
    this.workflow,
    this.replyAudioUrl,
    this.readback,
    this.asked,
    this.maxQuestions,
    this.buttons = const [],
    this.choices = const [],
    this.cards = const [],
    this.careerCards = const [],
    this.schemeResults = const [],
    this.replayed = false,
  });

  factory ChatTurn.fromJson(Json j) {
    final progress = j['progress'] as Json?;
    return ChatTurn(
      messageId: j['message_id'] as String,
      threadId: j['thread_id'] as String,
      workflow: j['workflow'] as String?,
      stage: j['stage'] as String,
      replyText: (j['reply_text'] as String?) ?? '',
      replyAudioUrl: j['reply_audio_url'] as String?,
      readback: j['readback'] as String?,
      asked: progress?['asked'] as int?,
      maxQuestions: progress?['max'] as int?,
      buttons: _strings(j['buttons']),
      choices: [
        for (final c in (j['choices'] as List? ?? const []))
          if (c is Json && c['id'] is String) ChoiceData.fromJson(c),
      ],
      cards: [
        for (final c in (j['cards'] as List? ?? const []))
          if (c is Json && c['kind'] == 'profile' && c['card'] is Json) KaabilCardData.fromJson(c['card'] as Json),
      ],
      careerCards: [
        for (final c in (j['cards'] as List? ?? const []))
          if (c is Json && c['kind'] == 'career' && c['card'] is Json) CareerCardData.fromJson(c['card'] as Json),
      ],
      schemeResults: [
        for (final c in (j['cards'] as List? ?? const []))
          if (c is Json && c['kind'] == 'scheme' && c['result'] is Json) SchemeResultData.fromJson(c['result'] as Json),
      ],
      replayed: (j['replayed'] as bool?) ?? false,
    );
  }

  final String messageId;
  final String threadId;
  final String? workflow;
  final String stage;
  final String replyText;
  final String? replyAudioUrl;
  final String? readback;
  final int? asked;
  final int? maxQuestions;
  final List<String> buttons;

  /// Tap answers for this question; empty when the question is answered by speaking or typing.
  final List<ChoiceData> choices;
  final List<KaabilCardData> cards;

  /// Plan my path results (stage career_results).
  final List<CareerCardData> careerCards;

  /// Find money results (stage eligibility_results).
  final List<SchemeResultData> schemeResults;
  final bool replayed;

  bool get isDone =>
      stage == 'saved' || stage == 'alert' || stage == 'career_results' || stage == 'eligibility_results';
}
