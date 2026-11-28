import 'models.dart' show Json;
import 'village_missions.dart' show ProofCheckData;

/// A vacancy. The employer sees processing state and the private transcript. The student feed has only
/// confirmed details and the student's own hire: where it stands, and the employer's name and number
/// once they accept.
class VillageJob {
  VillageJob.fromJson(Json json)
    : id = json['id'] as String,
      status = json['status'] as String? ?? 'published',
      details = Map.unmodifiable(json['details'] as Json),
      transcript = json['transcript'] as String? ?? '',
      note = json['note'] as String? ?? '',
      interested = json['interested'] == true,
      interestedCount = json['interested_count'] as int? ?? 0,
      hireId = json['hire_id'] as String?,
      hireStatus = json['hire_status'] as String?,
      employerName = json['employer_name'] as String?,
      employerPhone = json['employer_phone'] as String?,
      employerNote = json['employer_note'] as String?;

  final String id, status, transcript, note;
  final Json details;
  final bool interested;
  final int interestedCount;

  /// interested, accepted, declined, proof_sent, redo or confirmed; null before "I'm interested".
  final String? hireStatus;
  final String? hireId, employerName, employerPhone, employerNote;

  /// The employer said yes and the student can send (or resend) a photo of the work.
  bool get canSendProof => hireStatus == 'accepted' || hireStatus == 'redo';
}

/// A student who wants one of the employer's vacancies, as the employer sees them.
class HireData {
  HireData.fromJson(Json j)
    : id = j['id'] as String,
      jobId = j['job_id'] as String,
      role = j['role'] as String? ?? '',
      status = j['status'] as String,
      firstName = j['first_name'] as String? ?? '',
      studies = j['studies'] as String?,
      place = j['place'] as String?,
      skills = ((j['skills'] as List?) ?? const []).map((e) => '$e').toList(),
      cardVerified = j['card_verified'] == true,
      phone = j['phone'] as String?,
      attempts = j['attempts'] as int? ?? 0,
      check = j['check'] == null ? null : ProofCheckData.fromJson(j['check'] as Json),
      flags = ((j['flags'] as List?) ?? const []).map((e) => '$e').toList(),
      employerNote = j['employer_note'] as String?;

  final String id, jobId, role, status, firstName;
  final String? studies, place, phone, employerNote;
  final List<String> skills, flags;
  final bool cardVerified;
  final int attempts;

  /// The Proof Checker's advice on the photo, once one is sent.
  final ProofCheckData? check;
}
