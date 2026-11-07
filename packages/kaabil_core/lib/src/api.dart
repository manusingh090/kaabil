/// Hand-written client for the Kaabil API (infra/openapi.yaml). To be replaced by a generated client (checklist B).
library;

import 'dart:convert';

import 'package:http/http.dart' as http;

import 'models.dart';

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
  Future<AuthResult> verifyOtp(String phone, String code, {bool create = true}) async =>
      AuthResult.fromJson(await _post('/auth/verify', {'phone': phone, 'code': code, 'create': create}));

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
}
