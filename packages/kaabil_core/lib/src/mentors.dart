/// Mentors and cohorts (server/openapi.json, tag "mentors and cohorts"): organisations give mentors;
/// each mentor runs cohorts with a group chat, one-to-one chats, endorsements and referrals.
/// Demo build, open by design: phone numbers are included so people can call each other.
library;

import 'models.dart' show Json;

DateTime? _date(Object? v) => v is String ? DateTime.tryParse(v) : null;
List<String> _strings(Object? v) => ((v as List?) ?? const []).map((e) => '$e').toList();

class PersonData {
  const PersonData({
    required this.id,
    required this.name,
    required this.role,
    required this.lang,
    this.phone,
    this.studies,
    this.place,
    this.careers = const [],
  });

  factory PersonData.fromJson(Json j) => PersonData(
        id: j['id'] as String,
        name: (j['name'] as String?) ?? '',
        role: (j['role'] as String?) ?? 'student',
        lang: (j['lang'] as String?) ?? 'hi',
        phone: j['phone'] as String?,
        studies: j['studies'] as String?,
        place: j['place'] as String?,
        careers: _strings(j['careers']),
      );

  final String id;
  final String name;
  final String role;
  final String lang;
  final String? phone;
  final String? studies;
  final String? place;
  final List<String> careers;
}

class OrganisationData {
  const OrganisationData({required this.id, required this.name, required this.kind, required this.verified});

  factory OrganisationData.fromJson(Json j) => OrganisationData(
        id: j['id'] as String,
        name: (j['name'] as String?) ?? '',
        kind: (j['kind'] as String?) ?? 'ngo',
        verified: (j['verified'] as bool?) ?? false,
      );

  final String id;
  final String name;
  final String kind;
  final bool verified;
}

class MentorBriefData {
  const MentorBriefData({required this.id, required this.name, required this.title, this.phone, this.organisation});

  factory MentorBriefData.fromJson(Json j) => MentorBriefData(
        id: j['id'] as String,
        name: (j['name'] as String?) ?? '',
        title: (j['title'] as String?) ?? '',
        phone: j['phone'] as String?,
        organisation: j['organisation'] is Json ? OrganisationData.fromJson(j['organisation'] as Json) : null,
      );

  final String id;
  final String name;
  final String title;
  final String? phone;
  final OrganisationData? organisation;
}

class MemberData {
  const MemberData({required this.person, required this.status});

  factory MemberData.fromJson(Json j) =>
      MemberData(person: PersonData.fromJson(j['person'] as Json), status: (j['status'] as String?) ?? 'member');

  final PersonData person;

  /// requested, member or left.
  final String status;
}

/// A cohort; [members] is filled only by `GET /cohorts/{id}`.
class CohortData {
  const CohortData({
    required this.id,
    required this.name,
    required this.about,
    required this.mentor,
    required this.careerTitles,
    required this.languages,
    required this.open,
    required this.announceOnly,
    required this.membersCount,
    required this.conversationId,
    this.district,
    this.pinned,
    this.myStatus,
    this.why = const [],
    this.members = const [],
  });

  factory CohortData.fromJson(Json j) => CohortData(
        id: j['id'] as String,
        name: (j['name'] as String?) ?? '',
        about: (j['about'] as String?) ?? '',
        mentor: MentorBriefData.fromJson(j['mentor'] as Json),
        careerTitles: _strings(j['career_titles']),
        languages: _strings(j['languages']),
        district: j['district'] as String?,
        open: (j['open'] as bool?) ?? true,
        announceOnly: (j['announce_only'] as bool?) ?? false,
        pinned: j['pinned'] as String?,
        membersCount: (j['members_count'] as int?) ?? 0,
        myStatus: j['my_status'] as String?,
        conversationId: j['conversation_id'] as String,
        why: _strings(j['why']),
        members: ((j['members'] as List?) ?? const []).cast<Json>().map(MemberData.fromJson).toList(),
      );

  final String id;
  final String name;
  final String about;
  final MentorBriefData mentor;
  final List<String> careerTitles;
  final List<String> languages;
  final String? district;
  final bool open;
  final bool announceOnly;
  final String? pinned;
  final int membersCount;

  /// The caller's membership: requested, member, left, or null.
  final String? myStatus;
  final String conversationId;

  /// How Kaabil decided to suggest it.
  final List<String> why;
  final List<MemberData> members;

  bool get joined => myStatus == 'member';
}

class ConversationData {
  const ConversationData({
    required this.id,
    required this.kind,
    required this.title,
    required this.membersCount,
    required this.canPost,
    required this.unread,
    this.cohortId,
    this.other,
    this.pinned,
    this.lastText,
    this.lastMessageAt,
  });

  factory ConversationData.fromJson(Json j) => ConversationData(
        id: j['id'] as String,
        kind: (j['kind'] as String?) ?? 'group',
        title: (j['title'] as String?) ?? '',
        cohortId: j['cohort_id'] as String?,
        other: j['other'] is Json ? PersonData.fromJson(j['other'] as Json) : null,
        membersCount: (j['members_count'] as int?) ?? 0,
        canPost: (j['can_post'] as bool?) ?? true,
        pinned: j['pinned'] as String?,
        lastText: j['last_text'] as String?,
        lastMessageAt: _date(j['last_message_at']),
        unread: (j['unread'] as int?) ?? 0,
      );

  final String id;

  /// group or direct.
  final String kind;
  final String title;
  final String? cohortId;

  /// Direct chats: the other person, with their phone number.
  final PersonData? other;
  final int membersCount;
  final bool canPost;
  final String? pinned;
  final String? lastText;
  final DateTime? lastMessageAt;
  final int unread;
}

class ChatMessageData {
  const ChatMessageData({
    required this.id,
    required this.senderId,
    required this.senderName,
    required this.senderRole,
    required this.mine,
    required this.text,
    required this.original,
    required this.lang,
    required this.translated,
    required this.hasVoice,
    required this.createdAt,
  });

  factory ChatMessageData.fromJson(Json j) {
    final sender = (j['sender'] as Json?) ?? const {};
    return ChatMessageData(
      id: j['id'] as String,
      senderId: (sender['id'] as String?) ?? '',
      senderName: (sender['name'] as String?) ?? '',
      senderRole: (sender['role'] as String?) ?? 'student',
      mine: (j['mine'] as bool?) ?? false,
      text: (j['text'] as String?) ?? '',
      original: (j['original'] as String?) ?? '',
      lang: (j['lang'] as String?) ?? 'hi',
      translated: (j['translated'] as bool?) ?? true,
      hasVoice: (j['has_voice'] as bool?) ?? false,
      createdAt: _date(j['created_at']) ?? DateTime.now(),
    );
  }

  final String id;
  final String senderId;
  final String senderName;
  final String senderRole;
  final bool mine;

  /// In the reader's language when a translation exists.
  final String text;
  final String original;
  final String lang;
  final bool translated;
  final bool hasVoice;
  final DateTime createdAt;
}

class MessagesData {
  const MessagesData({required this.conversation, required this.messages, required this.serverTime});

  factory MessagesData.fromJson(Json j) => MessagesData(
        conversation: ConversationData.fromJson(j['conversation'] as Json),
        messages: ((j['messages'] as List?) ?? const []).cast<Json>().map(ChatMessageData.fromJson).toList(),
        serverTime: (j['server_time'] as String?) ?? '',
      );

  final ConversationData conversation;
  final List<ChatMessageData> messages;

  /// Send as `after` on the next poll.
  final String serverTime;
}

class MentorData {
  const MentorData({
    required this.brief,
    required this.careerTitles,
    required this.languages,
    required this.helpOffered,
    required this.cohorts,
    this.district,
  });

  factory MentorData.fromJson(Json j) => MentorData(
        brief: MentorBriefData.fromJson(j),
        careerTitles: _strings(j['career_titles']),
        languages: _strings(j['languages']),
        helpOffered: (j['help_offered'] as String?) ?? '',
        district: j['district'] as String?,
        cohorts: ((j['cohorts'] as List?) ?? const []).cast<Json>().map(CohortData.fromJson).toList(),
      );

  final MentorBriefData brief;
  final List<String> careerTitles;
  final List<String> languages;
  final String helpOffered;
  final String? district;
  final List<CohortData> cohorts;
}

class OpeningData {
  const OpeningData({required this.id, required this.title, required this.kind, required this.about, this.organisation, this.district});

  factory OpeningData.fromJson(Json j) => OpeningData(
        id: j['id'] as String,
        title: (j['title'] as String?) ?? '',
        kind: (j['kind'] as String?) ?? 'job',
        about: (j['about'] as String?) ?? '',
        organisation: j['organisation'] is Json ? OrganisationData.fromJson(j['organisation'] as Json) : null,
        district: j['district'] as String?,
      );

  final String id;
  final String title;
  final String kind;
  final String about;
  final OrganisationData? organisation;
  final String? district;
}

class EndorsementData {
  const EndorsementData({required this.id, required this.skill, required this.note, required this.mentorName, this.organisation});

  factory EndorsementData.fromJson(Json j) => EndorsementData(
        id: j['id'] as String,
        skill: (j['skill'] as String?) ?? '',
        note: (j['note'] as String?) ?? '',
        mentorName: (j['mentor_name'] as String?) ?? '',
        organisation: j['organisation'] as String?,
      );

  final String id;
  final String skill;
  final String note;
  final String mentorName;
  final String? organisation;
}

/// A job a mentor can refer mentees to: an organisation's opening ([source] `opening`) or an employer's
/// vacancy published from WhatsApp (`employer_job`). `GET /mentor/jobs`.
class JobData {
  const JobData({
    required this.source,
    required this.id,
    required this.title,
    required this.kind,
    this.employer,
    this.place,
    this.about = '',
    this.careerIds = const [],
    this.skills = const [],
    this.pay,
    this.openings,
    this.link,
    this.openUntil,
    this.fitsYourPaths = false,
    this.nearYou = false,
    this.referred = const [],
  });

  factory JobData.fromJson(Json j) => JobData(
        source: (j['source'] as String?) ?? 'opening',
        id: j['id'] as String,
        title: (j['title'] as String?) ?? '',
        kind: (j['kind'] as String?) ?? 'job',
        employer: j['employer'] as String?,
        place: j['place'] as String?,
        about: (j['about'] as String?) ?? '',
        careerIds: _strings(j['career_ids']),
        skills: _strings(j['skills']),
        pay: j['pay'] as String?,
        openings: j['openings'] as int?,
        link: j['link'] as String?,
        openUntil: _date(j['open_until']),
        fitsYourPaths: (j['fits_your_paths'] as bool?) ?? false,
        nearYou: (j['near_you'] as bool?) ?? false,
        referred: _strings(j['referred']),
      );

  final String source;
  final String id;
  final String title;

  /// job, internship or task (openings); the pay period (employer jobs).
  final String kind;
  final String? employer;
  final String? place;
  final String about;
  final List<String> careerIds;
  final List<String> skills;
  final String? pay;
  final int? openings;
  final String? link;
  final DateTime? openUntil;
  final bool fitsYourPaths;
  final bool nearYou;

  /// The mentor's mentees already referred to it.
  final List<String> referred;

  bool get fromWhatsApp => source == 'employer_job';
}

/// A student under the mentor (`GET /mentor/mentees`): in one of their groups ([via] `group`) or only
/// in a one-to-one chat (`chat`), with where they stand. Demo build: [phone] is included so the mentor can call.
class MenteeData {
  const MenteeData({
    required this.id,
    required this.name,
    this.phone,
    this.lang = 'hi',
    this.studies,
    this.place,
    this.careers = const [],
    this.via = 'group',
    this.cohorts = const [],
    this.joinedAt,
    this.hasCard = false,
    this.proofs = 0,
    this.toSign = 0,
    this.referrals = 0,
    this.vouched = 0,
  });

  factory MenteeData.fromJson(Json j) => MenteeData(
        id: j['id'] as String,
        name: (j['name'] as String?) ?? '',
        phone: j['phone'] as String?,
        lang: (j['lang'] as String?) ?? 'hi',
        studies: j['studies'] as String?,
        place: j['place'] as String?,
        careers: _strings(j['careers']),
        via: (j['via'] as String?) ?? 'group',
        cohorts: _strings(j['cohorts']),
        joinedAt: _date(j['joined_at']),
        hasCard: (j['has_card'] as bool?) ?? false,
        proofs: (j['proofs'] as int?) ?? 0,
        toSign: (j['to_sign'] as int?) ?? 0,
        referrals: (j['referrals'] as int?) ?? 0,
        vouched: (j['vouched'] as int?) ?? 0,
      );

  final String id;
  final String name;
  final String? phone;
  final String lang;
  final String? studies;
  final String? place;
  final List<String> careers;
  final String via;

  /// The mentor's groups the student is in.
  final List<String> cohorts;
  final DateTime? joinedAt;

  /// Know me is done and the Kaabil Card is made.
  final bool hasCard;

  /// Village Missions approved (Proofs of Skill).
  final int proofs;

  /// Mission photos waiting for this mentor.
  final int toSign;

  /// Jobs this mentor referred them to.
  final int referrals;

  /// Skills this mentor vouched for.
  final int vouched;
}

class ReferralData {
  const ReferralData({
    required this.id,
    required this.mentorName,
    required this.note,
    required this.status,
    this.opening,
    this.job,
    this.student,
  });

  factory ReferralData.fromJson(Json j) => ReferralData(
        id: j['id'] as String,
        opening: j['opening'] is Json ? OpeningData.fromJson(j['opening'] as Json) : null,
        job: j['job'] is Json ? JobData.fromJson(j['job'] as Json) : null,
        student: j['student'] is Json ? PersonData.fromJson(j['student'] as Json) : null,
        mentorName: (j['mentor_name'] as String?) ?? '',
        note: (j['note'] as String?) ?? '',
        status: (j['status'] as String?) ?? 'sent',
      );

  final String id;
  final OpeningData? opening;

  /// The job referred to, from either source.
  final JobData? job;
  final PersonData? student;
  final String mentorName;
  final String note;

  /// sent, seen, applied, selected or not_selected.
  final String status;
}

/// `GET /mentor/students/{id}`: what a mentor sees about a student.
class StudentPageData {
  const StudentPageData({required this.person, required this.cohorts, required this.endorsements, required this.referrals});

  factory StudentPageData.fromJson(Json j) => StudentPageData(
        person: PersonData.fromJson(j['person'] as Json),
        cohorts: ((j['cohorts'] as List?) ?? const []).cast<Json>().map(CohortData.fromJson).toList(),
        endorsements: ((j['endorsements'] as List?) ?? const []).cast<Json>().map(EndorsementData.fromJson).toList(),
        referrals: ((j['referrals'] as List?) ?? const []).cast<Json>().map(ReferralData.fromJson).toList(),
      );

  final PersonData person;
  final List<CohortData> cohorts;
  final List<EndorsementData> endorsements;
  final List<ReferralData> referrals;
}
