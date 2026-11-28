/// Models for Village Missions (server/openapi.json, tag "village missions"): real village tasks a
/// student does with photo proof, signed by their mentor. Named `Village...` so they do not clash with
/// the earlier PoC's `Mission` models in models.dart.
library;

import 'models.dart' show Json;

DateTime? _date(Object? v) => v is String ? DateTime.tryParse(v) : null;

/// Where one mission's CSR money goes (whole rupees). Nothing is paid out in the prototype.
class MissionPayData {
  const MissionPayData({required this.student, required this.mentor, required this.kaabil});

  factory MissionPayData.fromJson(Json j) => MissionPayData(
        student: (j['student'] as int?) ?? 0,
        mentor: (j['mentor'] as int?) ?? (j['teacher'] as int?) ?? 0,
        kaabil: (j['kaabil'] as int?) ?? 0,
      );

  final int student;

  /// For the mentor who signs the proof.
  final int mentor;
  final int kaabil;

  int get total => student + mentor + kaabil;
}

/// One mission, in the language asked for. [status] is null until the student accepts it, then
/// accepted, submitted (waiting for the mentor), approved or redo (a new photo is needed, see [mentorNote]).
class VillageMission {
  VillageMission({
    required this.id,
    required this.title,
    required this.why,
    required this.steps,
    required this.skill,
    required this.pay,
    required this.fundedBy,
    required this.minutes,
    this.taskId,
    this.status,
    this.mentorNote,
    this.submittedAt,
  });

  factory VillageMission.fromJson(Json j) => VillageMission(
        id: j['id'] as String,
        title: (j['title'] as String?) ?? '',
        why: (j['why'] as String?) ?? '',
        steps: ((j['steps'] as List?) ?? const []).map((e) => '$e').toList(),
        skill: (j['skill'] as String?) ?? '',
        pay: MissionPayData.fromJson((j['pay'] as Json?) ?? const {}),
        fundedBy: (j['funded_by'] as String?) ?? '',
        minutes: (j['minutes'] as int?) ?? 0,
        taskId: j['task_id'] as String?,
        status: j['status'] as String?,
        mentorNote: j['mentor_note'] as String?,
        submittedAt: _date(j['submitted_at']),
      );

  final String id;
  final String title;
  final String why;
  final List<String> steps;
  final String skill;
  final MissionPayData pay;
  final String fundedBy;
  final int minutes;
  final String? taskId;
  final String? status;
  final String? mentorNote;
  final DateTime? submittedAt;

  bool get isMine => status != null;
  bool get canSendPhoto => status == 'accepted' || status == 'redo';
}

/// The student's share of approved missions, recorded in the ledger.
class MissionEarnings {
  const MissionEarnings({this.approved = 0, this.owed = 0, this.heldForGuardian = 0});

  factory MissionEarnings.fromJson(Json j) => MissionEarnings(
        approved: (j['approved'] as int?) ?? 0,
        owed: (j['owed'] as int?) ?? 0,
        heldForGuardian: (j['held_for_guardian'] as int?) ?? 0,
      );

  final int approved;
  final int owed;

  /// Kept for a guardian: the student is not known to be 18 or over.
  final int heldForGuardian;

  int get total => owed + heldForGuardian;
}

class VillageMissionsData {
  VillageMissionsData({required this.hasMentor, required this.earnings, required this.missions});

  factory VillageMissionsData.fromJson(Json j) => VillageMissionsData(
        hasMentor: (j['has_mentor'] as bool?) ?? false,
        earnings: MissionEarnings.fromJson((j['earnings'] as Json?) ?? const {}),
        missions: ((j['missions'] as List?) ?? const []).cast<Json>().map(VillageMission.fromJson).toList(),
      );

  /// Missions need a mentor to sign them: false until the student joins a mentor's group.
  final bool hasMentor;
  final MissionEarnings earnings;

  /// The student's own missions first, then open ones.
  final List<VillageMission> missions;
}

class ProofSentData {
  ProofSentData({required this.taskId, required this.status, required this.note});

  factory ProofSentData.fromJson(Json j) => ProofSentData(
        taskId: j['task_id'] as String,
        status: (j['status'] as String?) ?? 'submitted',
        note: (j['note'] as String?) ?? '',
      );

  final String taskId;
  final String status;
  final String note;
}

/// The Proof Checker's advice on one photo. The mentor decides.
class ProofCheckData {
  ProofCheckData({
    required this.showsTask,
    required this.whatItShows,
    required this.facesPresent,
    required this.aiChecked,
    required this.reused,
    required this.gps,
    this.lat,
    this.lng,
    this.takenAt,
    required this.time,
    this.camera,
    this.software,
    this.editedWith,
    this.contentCredentials = false,
    this.aiTool,
    this.looksAiMade = 'not_sure',
    this.aiClues = '',
    this.aiGenerated = 'no_signs',
    this.reusedFrom,
    this.place = 'not_sure',
    this.placeFrom,
    this.siteVillage,
    this.siteDistanceM,
    this.siteRadiusM,
    this.siteApproximate = false,
    this.phoneGapM,
    this.look = 'fine',
    this.summary = '',
  });

  factory ProofCheckData.fromJson(Json j) => ProofCheckData(
        showsTask: (j['shows_task'] as String?) ?? 'not_sure',
        whatItShows: (j['what_it_shows'] as String?) ?? '',
        facesPresent: (j['faces_present'] as bool?) ?? false,
        aiChecked: (j['ai_checked'] as bool?) ?? false,
        reused: (j['reused'] as bool?) ?? false,
        gps: (j['gps'] as String?) ?? 'missing',
        lat: (j['lat'] as num?)?.toDouble(),
        lng: (j['lng'] as num?)?.toDouble(),
        takenAt: _date(j['taken_at']),
        time: (j['time'] as String?) ?? 'not_sure',
        camera: j['camera'] as String?,
        software: j['software'] as String?,
        editedWith: j['edited_with'] as String?,
        contentCredentials: (j['content_credentials'] as bool?) ?? false,
        aiTool: j['ai_tool'] as String?,
        looksAiMade: (j['looks_ai_made'] as String?) ?? 'not_sure',
        aiClues: (j['ai_clues'] as String?) ?? '',
        aiGenerated: (j['ai_generated'] as String?) ?? 'no_signs',
        reusedFrom: j['reused_from'] as String?,
        place: (j['place'] as String?) ?? 'not_sure',
        placeFrom: j['place_from'] as String?,
        siteVillage: j['site_village'] as String?,
        siteDistanceM: (j['site_distance_m'] as num?)?.toInt(),
        siteRadiusM: (j['site_radius_m'] as num?)?.toInt(),
        siteApproximate: (j['site_approximate'] as bool?) ?? false,
        phoneGapM: (j['phone_gap_m'] as num?)?.toInt(),
        look: (j['look'] as String?) ?? 'fine',
        summary: (j['summary'] as String?) ?? '',
      );

  /// met, not_met or not_sure.
  final String showsTask;
  final String whatItShows;
  final bool facesPresent;
  final bool aiChecked;
  final bool reused;

  /// present or missing.
  final String gps;
  final double? lat;
  final double? lng;
  final DateTime? takenAt;

  /// Was it taken after the mission was accepted? met, not_met or not_sure.
  final String time;

  /// Camera make and model from the photo's metadata; null for most screenshots, downloads and AI images.
  final String? camera;
  final String? software;

  /// An editing app the metadata names (Photoshop, Snapseed...).
  final String? editedWith;

  /// C2PA Content Credentials are in the file.
  final bool contentCredentials;

  /// An AI tool the metadata names (Midjourney, Stable Diffusion, the IPTC "made by AI" label...).
  final String? aiTool;

  /// The vision model's view: yes, no or not_sure. Advice only.
  final String looksAiMade;
  final String aiClues;

  /// likely (the file names an AI tool), possible (AI signs or an AI-tool size without camera details)
  /// or no_signs (which does not prove a real photo).
  final String aiGenerated;

  /// Whose earlier photo it matches: other_student, own_other_mission or own_redo; null when new.
  final String? reusedFrom;

  /// Taken at the mission's place? met, not_met or not_sure (no location, or no place set for it).
  final String place;

  /// Where the location came from: photo (its own GPS) or phone (when the proof was sent).
  final String? placeFrom;
  final String? siteVillage;
  final int? siteDistanceM;
  final int? siteRadiusM;

  /// The place is only the village centre, so anywhere in the village counts.
  final bool siteApproximate;

  /// Distance between the photo's and the phone's location, when both are known.
  final int? phoneGapM;

  /// fine or closely, worked out on the server from the serious findings.
  final String look;

  /// "Looks fine" or "Look closely: N things to check".
  final String summary;
}

/// A photo the mentor has to sign.
class MissionReviewData {
  MissionReviewData({
    required this.taskId,
    required this.studentId,
    required this.studentName,
    required this.cohortName,
    required this.missionId,
    required this.title,
    required this.photoShows,
    required this.pay,
    this.submittedAt,
    required this.attempts,
    required this.check,
    required this.flags,
  });

  factory MissionReviewData.fromJson(Json j) => MissionReviewData(
        taskId: j['task_id'] as String,
        studentId: j['student_id'] as String,
        studentName: (j['student_name'] as String?) ?? '',
        cohortName: (j['cohort_name'] as String?) ?? '',
        missionId: j['mission_id'] as String,
        title: (j['title'] as String?) ?? '',
        photoShows: (j['photo_shows'] as String?) ?? '',
        pay: MissionPayData.fromJson((j['pay'] as Json?) ?? const {}),
        submittedAt: _date(j['submitted_at']),
        attempts: (j['attempts'] as int?) ?? 1,
        check: ProofCheckData.fromJson((j['check'] as Json?) ?? const {}),
        flags: ((j['flags'] as List?) ?? const []).map((e) => '$e').toList(),
      );

  final String taskId;
  final String studentId;
  final String studentName;
  /// The mentor's group the student is in.
  final String cohortName;
  final String missionId;
  final String title;
  final String photoShows;
  final MissionPayData pay;
  final DateTime? submittedAt;
  final int attempts;
  final ProofCheckData check;

  /// Reasons to look closely, most serious first; empty when everything looks fine.
  final List<String> flags;
}

class MissionDecisionData {
  MissionDecisionData({required this.taskId, required this.status, this.studentRupees = 0, this.mentorRupees = 0});

  factory MissionDecisionData.fromJson(Json j) => MissionDecisionData(
        taskId: j['task_id'] as String,
        status: (j['status'] as String?) ?? '',
        studentRupees: (j['student_rupees'] as int?) ?? 0,
        mentorRupees: (j['mentor_rupees'] as int?) ?? 0,
      );

  final String taskId;
  final String status;
  final int studentRupees;
  final int mentorRupees;
}

/// A mentor-signed Proof of Skill, shown on the Kaabil Card.
class SkillProofData {
  SkillProofData({
    required this.missionId,
    required this.title,
    required this.skill,
    this.verifiedOn,
    this.confirmedBy,
  });

  factory SkillProofData.fromJson(Json j) => SkillProofData(
        missionId: j['mission_id'] as String,
        title: (j['title'] as String?) ?? '',
        skill: (j['skill'] as String?) ?? '',
        verifiedOn: _date(j['verified_on']),
        confirmedBy: j['confirmed_by'] as String?,
      );

  final String missionId;
  final String title;
  final String skill;
  final DateTime? verifiedOn;

  /// The employer who confirmed the work, for a job (null for a teacher-signed mission).
  final String? confirmedBy;
}
