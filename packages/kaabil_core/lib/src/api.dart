/// Hand-written client for the Kaabil API (infra/openapi.yaml). To be replaced by a generated client (checklist B).
library;

import 'dart:convert';

import 'package:http/http.dart' as http;

import 'career.dart';
import 'career_money.dart';
import 'employer_jobs.dart';
import 'forms.dart';
import 'mentors.dart';
import 'models.dart';
import 'modules.dart';
import 'money.dart';
import 'near_me.dart';
import 'notifications.dart';
import 'profile.dart';
import 'student.dart';
import 'teacher.dart';
import 'village_missions.dart';

/// Every non-2xx response. [code] is the server's error code, e.g. "invalid_code", "forbidden", "no_account".
class ApiException implements Exception {
  ApiException(this.status, this.code, this.message);

  final int status;
  final String code;
  final String message;

  bool get isNetwork => status == 0;

  @override
  String toString() => message;
}

class KaabilApi {
  KaabilApi({required this.baseUrl, this.token, http.Client? client}) : _http = client ?? http.Client();

  String baseUrl;
  String? token;
  final http.Client _http;

  Uri _uri(String path, [Map<String, String>? query]) {
    final base = baseUrl.endsWith('/') ? baseUrl.substring(0, baseUrl.length - 1) : baseUrl;
    return Uri.parse('$base$path').replace(queryParameters: query);
  }

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (token != null) 'Authorization': 'Bearer $token',
      };

  Future<dynamic> _send(String method, String path, {Object? body, Map<String, String>? query}) async {
    final http.Response res;
    try {
      final req = http.Request(method, _uri(path, query))..headers.addAll(_headers);
      if (body != null) req.body = jsonEncode(body);
      res = await http.Response.fromStream(await _http.send(req));
    } catch (e) {
      throw ApiException(0, 'network', 'Cannot reach the Kaabil server at $baseUrl. Is it running?');
    }
    final text = utf8.decode(res.bodyBytes);
    final data = text.isEmpty ? null : _decode(text);
    if (res.statusCode >= 200 && res.statusCode < 300) return data;
    throw _error(res.statusCode, data);
  }

  static dynamic _decode(String text) {
    try {
      return jsonDecode(text);
    } on FormatException {
      return text;
    }
  }

  static ApiException _error(int status, dynamic data) {
    if (data is Map && data['error'] is Map) {
      final e = data['error'] as Map;
      return ApiException(status, '${e['code']}', '${e['message']}');
    }
    if (data is Map && data['detail'] is List && (data['detail'] as List).isNotEmpty) {
      final d = (data['detail'] as List).first as Map;
      final field = (d['loc'] as List?)?.where((p) => p != 'body').join('.') ?? '';
      return ApiException(status, 'validation_error', field.isEmpty ? '${d['msg']}' : '$field: ${d['msg']}');
    }
    return ApiException(status, 'http_$status', 'Request failed ($status)');
  }

  Future<Json> _getObj(String path, [Map<String, String>? q]) async => (await _send('GET', path, query: q)) as Json;
  Future<List<Json>> _getList(String path, [Map<String, String>? q]) async =>
      ((await _send('GET', path, query: q)) as List).cast<Json>();
  Future<Json> _post(String path, [Object? body]) async => (await _send('POST', path, body: body ?? {})) as Json;

  // ---------------------------------------------------------------- auth

  Future<bool> health() async => ((await _send('GET', '/health')) as Json)['status'] == 'ok';

  /// Returns the OTP provider name ("dev" means the code is the fixed dev code, 123456).
  Future<String> sendOtp(String phone) async => (await _post('/auth/otp', {'phone': phone}))['provider'] as String;

  /// [create] false = log in only (partner portal): an unknown phone throws ApiException code "no_account".
  /// [signup] fields (name, lang, district, dob, role) are used only when the phone is new.
  Future<AuthResult> verifyOtp(String phone, String code, {bool create = true, Json signup = const {}}) async =>
      AuthResult.fromJson(await _post('/auth/verify', {...signup, 'phone': phone, 'code': code, 'create': create}));

  Future<UserInfo> me() async => UserInfo.fromJson(await _getObj('/auth/me'));

  // ---------------------------------------------------------------- missions and listings

  Future<List<Mission>> partnerMissions() async => (await _getList('/partner/missions')).map(Mission.fromJson).toList();

  Future<Mission> mission(String id) async => Mission.fromJson(await _getObj('/missions/$id'));

  Future<List<MissionTemplate>> missionTemplates() async =>
      (await _getList('/missions/templates')).map(MissionTemplate.fromJson).toList();

  /// Employer talent pool: verified skill counts in a district (counts under 3 come back null).
  Future<TalentPool> talentPool({String? district}) async =>
      TalentPool.fromJson(await _getObj('/partner/talent-pool', district == null ? null : {'district': district}));

  Future<Mission> createMission(MissionDraft draft) async => Mission.fromJson(await _post('/missions', draft.toJson()));

  Future<List<Attempt>> missionAttempts(String id) async =>
      (await _getList('/missions/$id/attempts')).map(Attempt.fromJson).toList();

  Future<List<Listing>> partnerListings() async => (await _getList('/partner/listings')).map(Listing.fromJson).toList();

  Future<Listing> listing(String id) async => Listing.fromJson(await _getObj('/listings/$id'));

  Future<Listing> createListing(ListingDraft draft) async => Listing.fromJson(await _post('/listings', draft.toJson()));

  Future<List<Application>> listingApplications(String id) async =>
      (await _getList('/listings/$id/applications')).map(Application.fromJson).toList();

  // ---------------------------------------------------------------- catalog and eligibility

  Future<List<Skill>> skills() async => (await _getList('/skills')).map(Skill.fromJson).toList();

  Future<List<Career>> careers() async => (await _getList('/careers')).map(Career.fromJson).toList();

  Future<List<SchemeSummary>> schemes() async => (await _getList('/schemes')).map(SchemeSummary.fromJson).toList();

  Future<List<SchemeResult>> checkEligibility(Json facts) async {
    final data = await _post('/eligibility/check', {'facts': facts});
    return (data['results'] as List).map((r) => SchemeResult.fromJson(r as Json)).toList();
  }

  Future<List<ModuleSummary>> modules() async => (await _getList('/modules')).map(ModuleSummary.fromJson).toList();

  // ---------------------------------------------------------------- credentials (public)

  Future<VerifyResult> verifyCredentialById(String id) async =>
      VerifyResult.fromJson(await _getObj('/credentials/verify/$id'));

  Future<VerifyResult> verifyCredential(Json vc, String signature) async =>
      VerifyResult.fromJson(await _post('/credentials/verify', {'vc': vc, 'signature': signature}));

  // ---------------------------------------------------------------- data changes and admin

  Future<ChangeRequest> submitChange(String table, String targetId, Json payload, String reason) async =>
      ChangeRequest.fromJson(await _post('/admin/change-requests',
          {'target_table': table, 'target_id': targetId, 'payload': payload, 'reason': reason}));

  Future<List<ChangeRequest>> reviewQueue({String status = 'pending'}) async =>
      (await _getList('/admin/review-queue', {'status': status})).map(ChangeRequest.fromJson).toList();

  Future<ChangeRequest> review(String id, {required bool approve, String note = ''}) async =>
      ChangeRequest.fromJson(await _post('/admin/review/$id', {'approve': approve, 'note': note}));

  Future<DistrictStats> adminStats() async => DistrictStats.fromJson(await _getObj('/admin/stats'));

  Future<UserInfo> createAccount(
          {required String role, required String phone, required String name, String? district, String? partnerType}) async =>
      UserInfo.fromJson(await _post('/admin/users',
          {'role': role, 'partner_type': partnerType, 'phone': phone, 'name': name, 'district': district}));

  Future<School> createSchool({required String name, required String district, String? udiseCode}) async =>
      School.fromJson(await _post('/admin/schools', {'name': name, 'district': district, 'udise_code': udiseCode}));

  Future<ReminderRun> runReminders({int daysAhead = 7}) async {
    final data = await _send('POST', '/admin/reminders/run', query: {'days_ahead': '$daysAhead'});
    return ReminderRun.fromJson(data as Json);
  }

  // ---------------------------------------------------------------- student app

  Future<dynamic> _multipart(String path, Map<String, String> fields,
      {List<int>? fileBytes, String fileField = 'audio', String filename = 'answer.m4a', Map<String, String>? query}) async {
    final http.Response res;
    try {
      final req = http.MultipartRequest('POST', _uri(path, query))..fields.addAll(fields);
      if (token != null) req.headers['Authorization'] = 'Bearer $token';
      if (fileBytes != null) req.files.add(http.MultipartFile.fromBytes(fileField, fileBytes, filename: filename));
      res = await http.Response.fromStream(await _http.send(req));
    } catch (e) {
      throw ApiException(0, 'network', 'Cannot reach the Kaabil server at $baseUrl. Is it running?');
    }
    final text = utf8.decode(res.bodyBytes);
    final data = text.isEmpty ? null : _decode(text);
    if (res.statusCode >= 200 && res.statusCode < 300) return data;
    throw _error(res.statusCode, data);
  }

  Future<UserInfo> updateMe({String? name, String? lang, String? district, String? dob}) async {
    final body = {'name': name, 'lang': lang, 'district': district, 'dob': dob}..removeWhere((_, v) => v == null);
    return UserInfo.fromJson((await _send('PATCH', '/auth/me', body: body)) as Json);
  }

  /// [kind]: app_use, voice, data_share or guardian.
  Future<void> grantConsent(String kind, {String grantedBy = 'self', String? audioKey}) async =>
      _post('/consent', {'kind': kind, 'granted_by': grantedBy, 'audio_key': audioKey});

  /// Speech to text on the server (faster-whisper, then the backups). 503 when no recogniser is available.
  Future<String> transcribe(List<int> audio, {String lang = 'hi', String filename = 'speech.m4a'}) async =>
      ((await _multipart('/speech/asr', {}, fileBytes: audio, fileField: 'file', filename: filename, query: {'lang': lang}))
          as Json)['text'] as String? ?? '';

  /// One Kahani turn. Send [answerText] or [audio]; with neither and an empty [history] you get the welcome question.
  Future<KahaniStep> kahaniNext(
      {required String lang,
      List<KahaniTurn> history = const [],
      String? answerText,
      List<int>? audio,
      String filename = 'answer.m4a'}) async {
    final fields = {'lang': lang, 'history': jsonEncode(history.map((t) => t.toJson()).toList())};
    if (answerText != null && answerText.trim().isNotEmpty) fields['answer_text'] = answerText.trim();
    return KahaniStep.fromJson((await _multipart('/kahani/next', fields, fileBytes: audio, filename: filename)) as Json);
  }

  Future<StudentProfile> extractProfile(List<String> transcripts, {String lang = 'hi'}) async =>
      StudentProfile.fromJson(await _post('/profile/extract', {'transcripts': transcripts, 'lang': lang}));

  Future<StudentProfile> myProfile() async => StudentProfile.fromJson(await _getObj('/profile/me'));

  /// Only the fields you pass are changed. A fact set to null is removed.
  Future<StudentProfile> updateProfile({Json? facts, List<ProfileSkill>? skills, Json? interests, Json? constraints}) async {
    final body = <String, dynamic>{
      if (facts != null) 'facts': facts,
      if (skills != null) 'skills': skills.map((s) => s.toJson()).toList(),
      if (interests != null) 'interests': interests,
      if (constraints != null) 'constraints': constraints,
    };
    return StudentProfile.fromJson((await _send('PUT', '/profile/me', body: body)) as Json);
  }

  Future<Recommendation> recommend() async => Recommendation.fromJson(await _getObj('/careers/recommend'));

  Future<Career> career(String id) async => Career.fromJson(await _getObj('/careers/$id'));

  Future<CareerPlan> makePlan(String careerId, {int weeklyHours = 5}) async =>
      CareerPlan.fromJson(await _post('/plan', {'career_id': careerId, 'weekly_hours': weeklyHours}));

  /// Null when the student has no plan yet.
  Future<CareerPlan?> myPlan() async {
    try {
      return CareerPlan.fromJson(await _getObj('/plan/me'));
    } on ApiException catch (e) {
      if (e.status == 404) return null;
      rethrow;
    }
  }

  Future<FutureSelfAnswer> askFutureSelf(String careerId, String question, {String lang = 'hi'}) async =>
      FutureSelfAnswer.fromJson(await _post('/future-self/ask', {'career_id': careerId, 'question': question, 'lang': lang}));

  /// Eligibility for every scheme. [facts] are merged over the stored profile facts; nothing is saved.
  Future<EligibilityCheck> checkSchemes([Json facts = const {}]) async =>
      EligibilityCheck.fromJson(await _post('/eligibility/check', {'facts': facts}));

  Future<ApplicationInfo> apply(String targetType, String targetId) async =>
      ApplicationInfo.fromJson(await _post('/applications', {'target_type': targetType, 'target_id': targetId}));

  Future<List<ApplicationInfo>> myApplications() async =>
      (await _getList('/me/applications')).map(ApplicationInfo.fromJson).toList();

  /// Open missions in the student's district.
  Future<List<Mission>> missions({String? district}) async =>
      (await _getList('/missions', {if (district != null) 'district': district})).map(Mission.fromJson).toList();

  /// [id] is the client UUID, so a retry after a dropped connection never makes a second attempt.
  Future<Attempt> submitAttempt(String missionId,
          {required String id, List<String> photoKeys = const [], String? audioKey, String transcript = ''}) async =>
      Attempt.fromJson(await _post('/missions/$missionId/attempts',
          {'id': id, 'photo_keys': photoKeys, 'audio_key': audioKey, 'transcript': transcript}));

  Future<List<Attempt>> myAttempts() async => (await _getList('/me/attempts')).map(Attempt.fromJson).toList();

  Future<List<Credential>> myCredentials() async => (await _getList('/me/credentials')).map(Credential.fromJson).toList();

  Future<Wallet> wallet() async => Wallet.fromJson(await _getObj('/wallet'));

  /// Adults only; minors get learning credits instead.
  Future<WalletEntry> payout(int amountInr) async =>
      WalletEntry.fromJson(await _post('/wallet/payout', {'amount_inr': amountInr}));

  /// Signs, then uploads [bytes]. Returns the storage key to attach to an attempt or message.
  Future<String> upload(List<int> bytes, {required String kind, required String ext, required String contentType}) async {
    final signed =
        SignedUpload.fromJson(await _post('/uploads/sign', {'kind': kind, 'ext': ext, 'content_type': contentType}));
    var target = Uri.parse(signed.uploadUrl);
    // Dev storage signs URLs with the server's own idea of its address; a phone must use the address it reached us on.
    if (target.path.startsWith('/uploads/local/')) {
      final base = _uri('/');
      target = target.replace(scheme: base.scheme, host: base.host, port: base.port);
    }
    final http.Response res;
    try {
      final req = http.Request(signed.method, target)
        ..headers.addAll(signed.headers)
        ..bodyBytes = bytes;
      res = await http.Response.fromStream(await _http.send(req));
    } catch (e) {
      throw ApiException(0, 'network', 'Upload failed: cannot reach storage');
    }
    if (res.statusCode >= 300) throw ApiException(res.statusCode, 'upload_failed', 'Upload failed (${res.statusCode})');
    return signed.key;
  }

  /// Offline outbox. Each event's id is a client UUID, so replays are reported as duplicates, never reapplied.
  Future<SyncResult> syncEvents(List<Json> events) async =>
      SyncResult.fromJson(await _post('/sync/events', {'source': 'direct', 'events': events}));

  // ---------------------------------------------------------------- teacher mode

  Future<List<StudentRow>> teacherClass() async => (await _getList('/teacher/class')).map(StudentRow.fromJson).toList();

  Future<List<Attempt>> pendingAttempts() async => (await _getList('/attempts/pending')).map(Attempt.fromJson).toList();

  /// Approval issues the credential (if the mission has a skill) and pays the student.
  Future<ReviewOutcome> reviewAttempt(String attemptId, {required bool approve, String note = ''}) async =>
      ReviewOutcome.fromJson(await _post('/attempts/$attemptId/approve', {'approve': approve, 'note': note}));

  /// Raw bytes of an uploaded photo or audio (the owner, their teacher, or an admin may read it).
  Future<List<int>> download(String key) async {
    final http.Response res;
    try {
      final req = http.Request('GET', _uri('/uploads/object', {'key': key}));
      if (token != null) req.headers['Authorization'] = 'Bearer $token';
      res = await http.Response.fromStream(await _http.send(req));
    } catch (e) {
      throw ApiException(0, 'network', 'Cannot reach the Kaabil server at $baseUrl. Is it running?');
    }
    if (res.statusCode >= 300) throw _error(res.statusCode, _decode(utf8.decode(res.bodyBytes, allowMalformed: true)));
    return res.bodyBytes;
  }

  // ---------------------------------------------------------------- new backend: student profile
  // These call the rebuilt server (server/openapi.json). The methods above are for the earlier PoC server.

  /// Log in with a phone and the prototype's fixed code. Stores the token for later calls.
  /// A phone with an account keeps its role; a new phone becomes a student.
  Future<LoginResult> login(String phone, {String code = '1234', String lang = 'hi'}) async {
    final result = LoginResult.fromJson(await _post('/auth/verify', {'phone': phone, 'code': code, 'lang': lang}));
    token = result.token;
    return result;
  }

  Future<Me> getMe() async => Me.fromJson(await _getObj('/me'));

  Future<Me> updateAccount({String? name, String? lang}) async => Me.fromJson((await _send('PATCH', '/me', body: {
        if (name != null) 'name': name,
        if (lang != null) 'lang': lang,
      })) as Json);

  /// [kind] is app_use, voice or sensitive_facts.
  Future<Me> giveConsent(String kind) async => Me.fromJson(await _post('/me/consent', {'kind': kind}));

  /// One "Know me" turn. Start with [action] start and [button] profile and no [threadId]; then send
  /// [text] or [audio] with the returned thread id. Use [action] agree or change at the read-back.
  Future<ChatTurn> chatTurn({
    required String messageId,
    required String lang,
    String? threadId,
    String action = 'answer',
    String? button,
    String? text,
    String? choice,
    List<int>? audio,
    String filename = 'answer.m4a',
  }) async {
    final fields = {
      'message_id': messageId,
      'lang': lang,
      'action': action,
      if (threadId != null) 'thread_id': threadId,
      if (button != null) 'button': button,
      if (text != null && text.trim().isNotEmpty) 'text': text.trim(),
      if (choice != null) 'choice': choice,
    };
    return ChatTurn.fromJson((await _multipart('/chat/turn', fields, fileBytes: audio, filename: filename)) as Json);
  }

  /// The saved profile, or null when the student has not finished "Know me" yet.
  /// [lang] is the language for the Kaabil Card's words (the server translates once, then keeps it).
  Future<ProfileData?> getProfile({String? lang}) async {
    try {
      return ProfileData.fromJson(await _getObj('/profile/me', _lang(lang)));
    } on ApiException catch (e) {
      if (e.status == 404) return null;
      rethrow;
    }
  }

  /// Replace the five fields. The card is rebuilt and waits for the teacher's check again.
  Future<ProfileData> editProfile(ProfileFields fields, {String? lang}) async => ProfileData.fromJson(
      (await _send('PATCH', '/profile/me', body: {'fields': fields.toJson()}, query: _lang(lang))) as Json);

  /// Replace class or course and place (every value; null clears one). The card waits for the teacher again.
  Future<ProfileData> editStudies(Studies studies, {String? lang}) async => ProfileData.fromJson(
      (await _send('PUT', '/profile/me/studies', body: studies.toJson(), query: _lang(lang))) as Json);

  /// Delete the profile, the card and the conversations behind them. The account stays.
  Future<void> deleteProfile() async => _send('DELETE', '/profile/me');

  /// The public card behind a share code (no login needed).
  Future<KaabilCardData> getCard(String shareCode, {String? lang}) async =>
      KaabilCardData.fromJson((await _getObj('/cards/$shareCode', _lang(lang)))['card'] as Json);

  /// The latest Plan my path result, or null before the first plan.
  Future<CareerPlanData?> getCareerPlan() async {
    try {
      return CareerPlanData.fromJson(await _getObj('/careers/me'));
    } on ApiException catch (e) {
      if (e.status == 404) return null;
      rethrow;
    }
  }

  /// One path in full, with this student's status on every route.
  Future<CareerPathData> getCareerPath(String careerId, {String? lang}) async =>
      CareerPathData.fromJson(await _getObj('/careers/$careerId', _lang(lang)));

  /// Cost, scholarships, stipend, net cost, salary and payback month for each route of a path (or one
  /// route). A path with no cost data yet comes back with `available` false, not an error.
  Future<CareerCostData> getCareerCost(String careerId, {String? routeId, String? lang}) async =>
      CareerCostData.fromJson(
        await _getObj('/careers/$careerId/cost', {
          if (routeId != null) 'route_id': routeId,
          if (lang != null) 'lang': lang,
        }),
      );

  /// "I'm interested" or "this doesn't fit" (left out of the next plan). Returns the paths left out.
  Future<List<String>> careerFeedback(String careerId, {required bool interested, String? reason}) async {
    final body = await _send(
      'POST',
      '/careers/me/feedback',
      body: {'career_id': careerId, 'verdict': interested ? 'interested' : 'not_fit', 'reason': reason},
    );
    return ((body as Json)['excluded'] as List? ?? const []).map((e) => '$e').toList();
  }

  /// The latest Find money check, or null before the first check.
  Future<EligibilityData?> getEligibility() async {
    try {
      return EligibilityData.fromJson(await _getObj('/eligibility/me'));
    } on ApiException catch (e) {
      if (e.status == 404) return null;
      rethrow;
    }
  }

  /// Students: join a teacher's class with its 6-character code. Returns the account with the class.
  Future<Me> joinClass(String joinCode) async =>
      Me.fromJson(await _post('/me/class', {'join_code': joinCode.trim().toUpperCase()}));

  // ---------------------------------------------------------------- new backend: teacher endpoints (older; the app shows the mentor view)

  /// The teacher's classes with their join codes.
  Future<List<ClassData>> teacherClasses() async =>
      (await _getList('/teacher/classes')).map(ClassData.fromJson).toList();

  Future<ClassData> createClass({required String name, required String institution}) async =>
      ClassData.fromJson(await _post('/teacher/classes', {'name': name, 'institution': institution}));

  Future<List<AlertData>> teacherAlerts() async =>
      (await _getList('/teacher/alerts')).map(AlertData.fromJson).toList();

  Future<AlertData> closeAlert(String alertId) async =>
      AlertData.fromJson(await _post('/teacher/alerts/$alertId/close'));

  /// Students in the teacher's classes (or one class), newest first.
  Future<List<ClassStudentData>> teacherStudents({String? classId}) async =>
      (await _getList('/teacher/students', classId == null ? null : {'class_id': classId}))
          .map(ClassStudentData.fromJson)
          .toList();

  /// One of the teacher's students in full: profile, paths, scholarship statuses, open alerts.
  Future<ClassStudentDetail> teacherStudent(String studentId) async =>
      ClassStudentDetail.fromJson(await _getObj('/teacher/students/$studentId'));

  // ---------------------------------------------------------------- new backend: Village Missions

  Future<List<VillageJob>> availableJobs() async =>
      (await _getList('/jobs')).map(VillageJob.fromJson).toList();

  Future<List<VillageJob>> employerJobs() async =>
      (await _getList('/employer/jobs')).map(VillageJob.fromJson).toList();

  Future<void> attachJobAudio(String id, List<int> bytes, String filename) async {
    await _multipart('/employer/jobs/$id/audio', {}, fileBytes: bytes, filename: filename);
  }

  Future<void> publishJob(String id, Json details) async {
    await _post('/employer/jobs/$id/publish', details);
  }

  Future<void> closeJob(String id) async {
    await _send('POST', '/employer/jobs/$id/close');
  }

  Future<void> expressJobInterest(String id) async {
    await _send('POST', '/jobs/$id/interest');
  }

  /// A photo of the work, after the employer accepts; with the phone's location when allowed.
  Future<void> sendJobProof(String jobId, List<int> photo,
      {String filename = 'work.jpg', double? lat, double? lng, double? accuracyM}) async {
    await _multipart(
        '/jobs/$jobId/proof',
        {
          if (lat != null && lng != null) ...{'lat': '$lat', 'lng': '$lng'},
          if (lat != null && lng != null && accuracyM != null) 'accuracy_m': '$accuracyM',
        },
        fileBytes: photo,
        fileField: 'photo',
        filename: filename);
  }

  /// Employers: students for their vacancies (or one), newest first.
  Future<List<HireData>> employerHires({String? jobId}) async =>
      (await _getList('/employer/hires', jobId == null ? null : {'job_id': jobId})).map(HireData.fromJson).toList();

  /// Employers: accept (numbers are shared) or decline a student.
  Future<HireData> decideHire(String hireId, {required bool accept}) async => HireData.fromJson(
      await _post('/employer/hires/$hireId/decide', {'decision': accept ? 'accept' : 'decline'}));

  /// Employers: the work is done, or ask for a new photo ([note] is then required).
  Future<HireData> confirmHire(String hireId, {required bool done, String? note}) async =>
      HireData.fromJson(await _post('/employer/hires/$hireId/confirm', {
        'decision': done ? 'confirm' : 'redo',
        if (note != null) 'note': note,
      }));

  /// The proof photo (JPEG): for the student who sent it and the job's employer.
  Future<List<int>> hirePhoto(String hireId) async {
    final http.Response res;
    try {
      final req = http.Request('GET', _uri('/hires/$hireId/photo'));
      if (token != null) req.headers['Authorization'] = 'Bearer $token';
      res = await http.Response.fromStream(await _http.send(req));
    } catch (e) {
      throw ApiException(0, 'network', 'Cannot reach the Kaabil server at $baseUrl. Is it running?');
    }
    if (res.statusCode >= 300) throw _error(res.statusCode, _decode(utf8.decode(res.bodyBytes, allowMalformed: true)));
    return res.bodyBytes;
  }

  /// Missions: the student's own first, then open ones, with what each pays and the student's earnings.
  Future<VillageMissionsData> villageMissions({String? lang}) async =>
      VillageMissionsData.fromJson(await _getObj('/missions', _lang(lang)));

  /// Take a mission on. Throws 409 join_mentor_first when the student is in no mentor's group yet.
  Future<VillageMission> acceptVillageMission(String missionId, {String? lang}) async => VillageMission.fromJson(
      (await _send('POST', '/missions/$missionId/accept', body: {}, query: _lang(lang))) as Json);

  /// Send the proof photo. The Proof Checker reads it, then the mentor approves or asks for a new one.
  /// The proof photo, with the phone's location when the student allows it ([lat] and [lng] together).
  Future<ProofSentData> sendMissionProof(String missionId, List<int> photo,
          {String filename = 'proof.jpg', double? lat, double? lng, double? accuracyM}) async =>
      ProofSentData.fromJson((await _multipart(
          '/missions/$missionId/proof',
          {
            if (lat != null && lng != null) ...{'lat': '$lat', 'lng': '$lng'},
            if (lat != null && lng != null && accuracyM != null) 'accuracy_m': '$accuracyM',
          },
          fileBytes: photo,
          fileField: 'photo',
          filename: filename)) as Json);

  /// The proof photo (JPEG): only for the student who sent it and the mentor who signs it.
  Future<List<int>> missionPhoto(String taskId) async {
    final http.Response res;
    try {
      final req = http.Request('GET', _uri('/missions/tasks/$taskId/photo'));
      if (token != null) req.headers['Authorization'] = 'Bearer $token';
      res = await http.Response.fromStream(await _http.send(req));
    } catch (e) {
      throw ApiException(0, 'network', 'Cannot reach the Kaabil server at $baseUrl. Is it running?');
    }
    if (res.statusCode >= 300) throw _error(res.statusCode, _decode(utf8.decode(res.bodyBytes, allowMalformed: true)));
    return res.bodyBytes;
  }

  /// Mentors: mission photos from their mentees that wait for a decision, with the Proof Checker's advice.
  Future<List<MissionReviewData>> missionsToSign() async =>
      (await _getList('/mentor/missions')).map(MissionReviewData.fromJson).toList();

  /// Approve (Proof of Skill and money recorded) or ask for a new photo: [note] is then required.
  Future<MissionDecisionData> decideMission(String taskId, {required bool approve, String? note}) async =>
      MissionDecisionData.fromJson(await _post('/mentor/missions/$taskId/decide', {
        'decision': approve ? 'approve' : 'redo',
        if (note != null && note.trim().isNotEmpty) 'note': note.trim(),
      }));

  // ---------------------------------------------------------------- new backend: Fill any form

  /// The student's forms, newest first.
  Future<List<FormSummaryData>> listForms() async =>
      (await _getList('/forms')).map(FormSummaryData.fromJson).toList();

  /// Upload a blank fillable PDF. Throws 422 form_not_fillable for a scan, photo or flat PDF.
  Future<FormData> uploadForm(List<int> pdf, {String filename = 'form.pdf'}) async => FormData.fromJson(
      (await _multipart('/forms', {}, fileBytes: pdf, fileField: 'file', filename: filename)) as Json);

  Future<FormData> getForm(String formId) async => FormData.fromJson(await _getObj('/forms/$formId'));

  /// Answer questions (saved for the next forms too), change single boxes ([fields]; null undoes a
  /// change), or choose the documents to attach. A wrong answer throws 422 invalid_answer.
  Future<FormData> editForm(
    String formId, {
    Map<String, String>? answers,
    Map<String, Object?>? fields,
    List<String>? documentIds,
  }) async =>
      FormData.fromJson((await _send('PATCH', '/forms/$formId', body: {
        if (answers != null) 'answers': answers,
        if (fields != null) 'fields': fields,
        if (documentIds != null) 'document_ids': documentIds,
      })) as Json);

  /// Make the filled PDF (form, documents, checklist).
  Future<FormData> fillForm(String formId) async =>
      FormData.fromJson((await _send('POST', '/forms/$formId/fill', body: {})) as Json);

  /// A signed five-minute link to the filled PDF, to open in a browser tab or share.
  Future<Uri> formLink(String formId) async {
    final body = (await _send('POST', '/forms/$formId/link', body: {})) as Json;
    return Uri.parse('${body['url']}');
  }

  Future<void> deleteForm(String formId) async => _send('DELETE', '/forms/$formId');

  /// A spoken English answer as text, for the student to check before sending it.
  Future<String> hearFormAnswer(List<int> audio, {String filename = 'answer.m4a'}) async =>
      '${((await _multipart('/forms/hear', {}, fileBytes: audio, filename: filename)) as Json)['text'] ?? ''}';

  Future<List<StudentDocumentData>> listDocuments() async =>
      (await _getList('/documents')).map(StudentDocumentData.fromJson).toList();

  /// Upload a document (PDF, JPEG or PNG, at most 5 MB) of [type] (see [documentTypes]).
  Future<StudentDocumentData> addDocument(List<int> bytes,
          {required String type, required String title, String filename = 'document.pdf'}) async =>
      StudentDocumentData.fromJson((await _multipart('/documents', {'type': type, 'title': title},
          fileBytes: bytes, fileField: 'file', filename: filename)) as Json);

  Future<void> deleteDocument(String documentId) async => _send('DELETE', '/documents/$documentId');

  // ---------------------------------------------------------------- near me (map)

  /// Everything for the Near me map in one light request. Pass [lat]/[lon] once the student allowed
  /// location; without them the server centres on the student's district.
  Future<NearMeData> nearMe({double? lat, double? lon, double radiusKm = 40, String? career, String? lang}) async =>
      NearMeData.fromJson(await _getObj('/map', {
        if (lat != null) 'lat': lat.toStringAsFixed(5),
        if (lon != null) 'lon': lon.toStringAsFixed(5),
        'radius_km': radiusKm.toStringAsFixed(0),
        if (career != null) 'career': career,
        if (lang != null) 'lang': lang,
      }));

  Future<PlaceData> place(String placeId, {String? lang}) async =>
      PlaceData.fromJson(await _getObj('/places/$placeId', _lang(lang)));

  // ---------------------------------------------------------------- mentors and cohorts

  /// Cohorts ranked for the student, each with why Kaabil suggested it.
  Future<List<CohortData>> findCohorts({String? career, double? lat, double? lon, String? lang}) async =>
      (await _getList('/cohorts', {
        if (career != null) 'career': career,
        if (lat != null) 'lat': lat.toStringAsFixed(5),
        if (lon != null) 'lon': lon.toStringAsFixed(5),
        if (lang != null) 'lang': lang,
      }))
          .map(CohortData.fromJson)
          .toList();

  Future<List<CohortData>> myCohorts({String? lang}) async =>
      (await _getList('/cohorts/mine', _lang(lang))).map(CohortData.fromJson).toList();

  Future<CohortData> cohort(String cohortId, {String? lang}) async =>
      CohortData.fromJson(await _getObj('/cohorts/$cohortId', _lang(lang)));

  Future<CohortData> joinCohort(String cohortId, {String? lang}) async =>
      CohortData.fromJson((await _send('POST', '/cohorts/$cohortId/join', body: {}, query: _lang(lang))) as Json);

  Future<CohortData> leaveCohort(String cohortId, {String? lang}) async =>
      CohortData.fromJson((await _send('POST', '/cohorts/$cohortId/leave', body: {}, query: _lang(lang))) as Json);

  /// Mentors: accept, add or remove a student.
  Future<CohortData> decideMember(String cohortId, String studentId, String action) async =>
      CohortData.fromJson(await _post('/cohorts/$cohortId/members/$studentId', {'action': action}));

  /// Mentors: announce-only and the pinned note ('' clears it).
  Future<CohortData> updateCohort(String cohortId, {bool? announceOnly, String? pinned, bool? open}) async =>
      CohortData.fromJson((await _send('PATCH', '/cohorts/$cohortId', body: {
        if (announceOnly != null) 'announce_only': announceOnly,
        if (pinned != null) 'pinned': pinned,
        if (open != null) 'open': open,
      })) as Json);

  Future<MentorData> mentor(String mentorId, {String? lang}) async =>
      MentorData.fromJson(await _getObj('/mentors/$mentorId', _lang(lang)));

  Future<StudentPageData> mentorStudent(String studentId, {String? lang}) async =>
      StudentPageData.fromJson(await _getObj('/mentor/students/$studentId', _lang(lang)));

  Future<List<ConversationData>> conversations({String? lang}) async =>
      (await _getList('/conversations', _lang(lang))).map(ConversationData.fromJson).toList();

  /// The one-to-one chat with [userId] (a mentor for a student, a student for a mentor).
  Future<ConversationData> directChat(String userId) async =>
      ConversationData.fromJson(await _post('/conversations/direct', {'user_id': userId}));

  /// Messages oldest first in [lang]; poll with [after] = the last [MessagesData.serverTime].
  Future<MessagesData> messages(String conversationId, {String? after, String? lang}) async =>
      MessagesData.fromJson(await _getObj('/conversations/$conversationId/messages', {
        if (after != null) 'after': after,
        if (lang != null) 'lang': lang,
      }));

  Future<ChatMessageData> sendMessage(
    String conversationId, {
    String? text,
    String? lang,
    List<int>? audio,
    String filename = 'voice.webm',
  }) async =>
      ChatMessageData.fromJson((await _multipart(
        '/conversations/$conversationId/messages',
        {if (text != null && text.trim().isNotEmpty) 'text': text.trim(), if (lang != null) 'lang': lang},
        fileBytes: audio,
        filename: filename,
      )) as Json);

  /// A plain link the audio player can open (no login header needed).
  Uri voiceNoteUrl(String conversationId, String messageId) =>
      _uri('/conversations/$conversationId/audio/$messageId');

  Future<List<OpeningData>> openings({String? career}) async =>
      (await _getList('/openings', career == null ? null : {'career': career})).map(OpeningData.fromJson).toList();

  Future<EndorsementData> endorse(String studentId, String skill, {String note = ''}) async =>
      EndorsementData.fromJson(await _post('/endorsements', {'student_id': studentId, 'skill': skill, 'note': note}));

  /// Refer a mentee to an organisation's opening.
  Future<ReferralData> refer(String studentId, String openingId, {String note = ''}) async =>
      ReferralData.fromJson(await _post('/referrals', {'student_id': studentId, 'opening_id': openingId, 'note': note}));

  /// Refer a mentee to a job from `GET /mentor/jobs`, whichever its source.
  Future<ReferralData> referToJob(String studentId, JobData job, {String note = ''}) async =>
      ReferralData.fromJson(await _post('/referrals', {
        'student_id': studentId,
        if (job.fromWhatsApp) 'employer_job_id': job.id else 'opening_id': job.id,
        'note': note,
      }));

  /// Mentors: every job they can refer to (openings and WhatsApp vacancies), their paths and district first.
  Future<List<JobData>> mentorJobs() async => (await _getList('/mentor/jobs')).map(JobData.fromJson).toList();

  /// Mentors: students they can refer (group members, then one-to-one chats).
  Future<List<MenteeData>> mentees({String? lang}) async =>
      (await _getList('/mentor/mentees', _lang(lang))).map(MenteeData.fromJson).toList();

  // ---------------------------------------------------------------- new backend: mentor modules

  /// Mentors: their modules with sales and earnings (simulated payments).
  Future<MentorModulesData> myModules({String? lang}) async =>
      MentorModulesData.fromJson(await _getObj('/mentor/modules', _lang(lang)));

  /// Mentors: put a module on sale. [lessons] are {title, body, link?}; price 0 is free.
  Future<ModuleData> createModule({
    required String title,
    String about = '',
    List<String> careerIds = const [],
    String lang = 'hi',
    int price = 0,
    required List<LessonData> lessons,
  }) async =>
      ModuleData.fromJson(await _post('/mentor/modules', {
        'title': title,
        'about': about,
        'career_ids': careerIds,
        'lang': lang,
        'price': price,
        'lessons': [for (final l in lessons) l.toJson()],
      }));

  /// Mentors: change a module, or take it off sale with [active] false.
  Future<ModuleData> updateModule(String moduleId, {bool? active, int? price, String? title, String? about}) async =>
      ModuleData.fromJson((await _send('PATCH', '/mentor/modules/$moduleId', body: {
        if (active != null) 'active': active,
        if (price != null) 'price': price,
        if (title != null) 'title': title,
        if (about != null) 'about': about,
      })) as Json);

  /// Students: modules on sale, those for their plan's paths first.
  Future<List<ModuleData>> browseModules({String? career, String? lang}) async =>
      (await _getList('/modules', {if (career != null) 'career': career, ...?_lang(lang)})).map(ModuleData.fromJson).toList();

  Future<ModuleData> moduleDetail(String moduleId, {String? lang}) async =>
      ModuleData.fromJson(await _getObj('/modules/$moduleId', _lang(lang)));

  /// Students: buy (or open, when free). Demo: the payment is simulated. Safe to repeat.
  Future<PurchaseData> buyModule(String moduleId, {String? lang}) async =>
      PurchaseData.fromJson((await _send('POST', '/modules/$moduleId/buy', body: {}, query: _lang(lang))) as Json);

  Future<List<ReferralData>> referrals() async =>
      (await _getList('/referrals')).map(ReferralData.fromJson).toList();

  Future<ReferralData> setReferral(String referralId, String status) async =>
      ReferralData.fromJson((await _send('PATCH', '/referrals/$referralId', body: {'status': status})) as Json);

  // ---------------------------------------------------------------- in-app alerts

  /// Alerts newest first, written in [lang]. For older ones pass [NoticePage.nextBefore] as [before].
  Future<NoticePage> alerts({String? before, int limit = 20, String? lang}) async =>
      NoticePage.fromJson(await _getObj('/notifications', {
        'limit': '$limit',
        if (before != null) 'before': before,
        if (lang != null) 'lang': lang,
      }));

  /// The number on the bell.
  Future<int> unreadAlerts() async => ((await _getObj('/notifications/unread-count'))['count'] as int?) ?? 0;

  Future<NoticeData> readAlert(String alertId, {String? lang}) async => NoticeData.fromJson(
      (await _send('POST', '/notifications/$alertId/read', body: {}, query: _lang(lang))) as Json);

  static Map<String, String>? _lang(String? lang) => lang == null ? null : {'lang': lang};

  /// The link to share for a card.
  Uri cardLink(String shareCode) => _uri('/cards/$shareCode');
}
