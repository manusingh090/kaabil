import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'location.dart';

const _defineApi = String.fromEnvironment('KAABIL_API');

/// Where the API lives: the --dart-define, else this machine (web) or the Android emulator's host alias.
String profileServer() {
  if (_defineApi.isNotEmpty) return _defineApi;
  if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) return 'http://10.0.2.2:8000';
  return 'http://localhost:8000';
}

/// Languages the student can pick. Labels are written in that language.
const languages = {'hi': 'हिंदी', 'mr': 'मराठी', 'en': 'English'};

/// What the profile app shares between screens: the logged-in person, their language and their profile.
class ProfileState extends ChangeNotifier {
  ProfileState(this._prefs, {KaabilApi? api})
    : api = api ?? KaabilApi(baseUrl: _prefs.getString(_kServer) ?? profileServer()) {
    this.api.token ??= _prefs.getString(_kToken);
    lang = _prefs.getString(_kLang) ?? 'hi';
    _restoreNearMe();
  }

  static const _kServer = 'kaabil.profile.server';
  static const _kToken = 'kaabil.profile.token';
  static const _kLang = 'kaabil.profile.lang';
  static const _kNearMe = 'kaabil.nearme.last';
  static const _kLocation = 'kaabil.nearme.location';
  static const _kSpot = 'kaabil.nearme.spot';

  final SharedPreferences _prefs;
  final KaabilApi api;

  late String lang;
  Me? me;
  ProfileData? profile;

  /// The latest Plan my path result; null before the first plan.
  CareerPlanData? careerPlan;

  /// The latest Find money check; null before the first one.
  EligibilityData? eligibility;

  /// Mentors: Village Mission photos from their mentees waiting for their signature.
  List<MissionReviewData> missionsToSign = const [];

  /// True once a saved token was checked against the server (or there was none).
  bool ready = false;

  bool get signedIn => me != null && api.token != null;
  bool get isMentor => me?.role == 'mentor';

  /// The last Near me map, kept on the phone so the map opens at once next time.
  NearMeData? nearMe;

  /// The student allowed the device's location for Near me; [lastSpot] is where it was last.
  bool get locationAllowed => _prefs.getBool(_kLocation) ?? false;
  Spot? get lastSpot {
    final saved = _prefs.getString(_kSpot);
    if (saved == null) return null;
    final parts = saved.split(',').map(double.tryParse).toList();
    return parts.length == 2 && parts[0] != null && parts[1] != null ? (lat: parts[0]!, lon: parts[1]!) : null;
  }

  Future<void> setLocationAllowed(bool allowed, {Spot? spot}) async {
    await _prefs.setBool(_kLocation, allowed);
    if (spot != null) await _prefs.setString(_kSpot, '${spot.lat},${spot.lon}');
    if (!allowed) await _prefs.remove(_kSpot);
    notifyListeners();
  }

  /// One light request for the map; the result is kept for the next opening (not for a single path).
  Future<NearMeData> loadNearMe({Spot? at, String? career}) async {
    final data = await api.nearMe(lat: at?.lat, lon: at?.lon, career: career, lang: lang);
    if (career == null) {
      nearMe = data;
      await _prefs.setString(_kNearMe, jsonEncode(data.toJson()));
    }
    return data;
  }

  /// Fetch the map in the background when Home opens, so Near me shows at once.
  void prefetchNearMe() {
    loadNearMe(at: locationAllowed ? lastSpot : null).then((_) => notifyListeners(), onError: (Object _) {});
  }

  void _restoreNearMe() {
    final saved = _prefs.getString(_kNearMe);
    if (saved == null) return;
    try {
      nearMe = NearMeData.fromJson(jsonDecode(saved) as Map<String, dynamic>);
    } catch (_) {
      nearMe = null;
    }
  }

  /// The label in the student's language.
  String l(String en, String hi, String mr) => switch (lang) {
    'hi' => hi,
    'mr' => mr,
    _ => en,
  };

  Future<void> setLang(String value) async {
    lang = value;
    await _prefs.setString(_kLang, value);
    notifyListeners();
    if (!signedIn) return;
    // The server shows catalogue, plan and scholarship words in the account's language, so keep it in
    // step, then fetch what the student sees again in the chosen language.
    try {
      await _loadForRole();
    } on ApiException {
      // Keep what is on screen; it is fetched again next time.
    }
    notifyListeners();
  }

  /// Check a token saved from an earlier session; forget it if the server no longer accepts it.
  Future<void> restore() async {
    if (api.token != null) {
      try {
        me = await api.getMe();
        await _loadForRole();
      } on ApiException catch (e) {
        if (e.status == 401) await signOut();
      }
    }
    ready = true;
    notifyListeners();
  }

  Future<void> login(String phone) async {
    final result = await api.login(phone, lang: lang);
    me = result.user;
    await _prefs.setString(_kToken, result.token);
    if (!result.user.isStudent && !result.user.isEmployer && result.user.role != 'mentor') {
      // Students, mentors and employers for now. Teachers: the mentor view replaced the teacher view.
      await signOut();
      throw ApiException(
        403,
        'role_not_ready',
        l(
          'This app is for students, mentors and employers.',
          'यह ऐप छात्रों, मेंटरों और नियोक्ताओं के लिए है।',
          'हे ॲप विद्यार्थी, मार्गदर्शक आणि नियोक्त्यांसाठी आहे.',
        ),
      );
    }
    await _loadForRole();
    notifyListeners();
  }

  Future<void> _loadForRole() async {
    // Everyone's account follows the language chosen on this phone: WhatsApp transcription for
    // employers, and the words the server translates for students and mentors.
    if (me != null && me!.lang != lang) {
      try {
        me = await api.updateAccount(lang: lang);
      } on ApiException {
        // The screens still ask in the chosen language where they can; tried again next time.
      }
    }
    if (me?.isEmployer == true) return;
    if (isMentor) {
      await refreshMentor(); // the mentor screens load their own cohorts, chats, jobs and modules
      return;
    }
    await refreshProfile();
    await _loadCareerPlan();
    await _loadEligibility();
  }

  /// Mentors: the mission photos waiting for them. A failure keeps the screen working with none.
  Future<void> refreshMentor() async {
    try {
      missionsToSign = await api.missionsToSign();
    } on ApiException {
      missionsToSign = const [];
    }
    notifyListeners();
  }

  /// Mentors: approve a mission photo (Proof of Skill and money recorded) or ask for a new one with [note].
  Future<void> decideMission(String taskId, {required bool approve, String? note}) async {
    await api.decideMission(taskId, approve: approve, note: note);
    await refreshMentor();
  }

  Future<void> _loadEligibility() async {
    if (profile == null) return;
    try {
      eligibility = await api.getEligibility();
    } on ApiException {
      eligibility = null;
    }
  }

  Future<void> refreshEligibility() async {
    eligibility = await api.getEligibility();
    notifyListeners();
  }

  /// A missing plan is normal; a failed load only hides the saved plan until the next try.
  Future<void> _loadCareerPlan() async {
    if (profile == null) return;
    try {
      careerPlan = await api.getCareerPlan();
    } on ApiException {
      careerPlan = null;
    }
  }

  Future<void> signOut() async {
    api.token = null;
    me = null;
    profile = null;
    careerPlan = null;
    eligibility = null;
    missionsToSign = const [];
    nearMe = null;
    await _prefs.remove(_kToken);
    await _prefs.remove(_kNearMe);
    notifyListeners();
  }

  Future<void> refreshProfile() async {
    profile = await api.getProfile(lang: lang);
    notifyListeners();
  }

  /// Paths the student marked "interested" in this session (the server keeps the record).
  final interestedCareers = <String>{};

  /// "I'm interested" or "Not for me". A path that does not fit leaves the plan at once and is left
  /// out of the next plan.
  Future<void> careerFeedback(String careerId, {required bool interested}) async {
    final excluded = await api.careerFeedback(careerId, interested: interested);
    final plan = careerPlan;
    if (interested) {
      interestedCareers.add(careerId);
    } else {
      interestedCareers.remove(careerId);
      if (plan != null) {
        careerPlan = CareerPlanData(
          summary: plan.summary,
          cards: plan.cards.where((c) => c.careerId != careerId).toList(),
          ruledOut: plan.ruledOut,
          excluded: excluded,
        );
      }
    }
    notifyListeners();
  }

  Future<void> refreshCareerPlan() async {
    careerPlan = await api.getCareerPlan();
    notifyListeners();
  }

  Future<void> saveProfile(ProfileFields fields) async {
    profile = await api.editProfile(fields, lang: lang);
    notifyListeners();
  }

  Future<void> saveStudies(Studies studies) async {
    profile = await api.editStudies(studies, lang: lang);
    notifyListeners();
  }

  Future<void> deleteProfile() async {
    await api.deleteProfile();
    profile = null;
    careerPlan = null; // deleting the profile deletes the plan and the scholarship check too
    eligibility = null;
    notifyListeners();
  }
}
