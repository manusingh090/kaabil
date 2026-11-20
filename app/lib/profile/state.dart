import 'package:flutter/foundation.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:shared_preferences/shared_preferences.dart';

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
  }

  static const _kServer = 'kaabil.profile.server';
  static const _kToken = 'kaabil.profile.token';
  static const _kLang = 'kaabil.profile.lang';

  final SharedPreferences _prefs;
  final KaabilApi api;

  late String lang;
  Me? me;
  ProfileData? profile;

  /// The latest Plan my path result; null before the first plan.
  CareerPlanData? careerPlan;

  /// The latest Find money check; null before the first one.
  EligibilityData? eligibility;

  /// True once a saved token was checked against the server (or there was none).
  bool ready = false;

  bool get signedIn => me != null && api.token != null;

  /// The label in the student's language.
  String l(String en, String hi, String mr) => switch (lang) { 'hi' => hi, 'mr' => mr, _ => en };

  Future<void> setLang(String value) async {
    lang = value;
    await _prefs.setString(_kLang, value);
    notifyListeners();
    // The Kaabil Card's words come in the chosen language.
    if (signedIn && profile != null) {
      try {
        await refreshProfile();
      } on ApiException {
        // Keep the card in its current language; it is fetched again next time.
      }
    }
  }

  /// Check a token saved from an earlier session; forget it if the server no longer accepts it.
  Future<void> restore() async {
    if (api.token != null) {
      try {
        me = await api.getMe();
        await refreshProfile();
        await _loadCareerPlan();
        await _loadEligibility();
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
    if (!result.user.isStudent) {
      // The profile app is for students; other roles get their own views later.
      await signOut();
      throw ApiException(403, 'not_a_student', l('This app is for students.', 'यह ऐप छात्रों के लिए है।',
          'हे ॲप विद्यार्थ्यांसाठी आहे.'));
    }
    await refreshProfile();
    await _loadCareerPlan();
    await _loadEligibility();
    notifyListeners();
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
    await _prefs.remove(_kToken);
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
