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

  /// Teachers: their classes, profiles waiting for their check, and open alerts.
  List<ClassData> classes = const [];
  List<ProfileReviewData> toCheck = const [];
  List<AlertData> alerts = const [];

  /// Teachers: everyone in their classes, newest first.
  List<ClassStudentData> students = const [];

  /// Teachers: Village Mission photos waiting for their signature.
  List<MissionReviewData> missionsToSign = const [];

  /// True once a saved token was checked against the server (or there was none).
  bool ready = false;

  bool get signedIn => me != null && api.token != null;
  bool get isTeacher => me?.isTeacher ?? false;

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
    if (!result.user.isStudent && !result.user.isTeacher && !result.user.isEmployer) {
      await signOut();
      throw ApiException(
        403,
        'role_not_ready',
        l(
          'This account has no app view yet.',
          'इस खाते के लिए ऐप स्क्रीन अभी उपलब्ध नहीं है।',
          'या खात्यासाठी ॲप स्क्रीन अद्याप उपलब्ध नाही.',
        ),
      );
    }
    await _loadForRole();
    notifyListeners();
  }

  Future<void> _loadForRole() async {
    if (me?.isEmployer == true) {
      // WhatsApp transcription uses the account language chosen by the shopkeeper at login.
      if (me!.lang != lang) me = await api.updateAccount(lang: lang);
      return;
    }
    if (isTeacher) {
      await refreshTeacher();
      return;
    }
    await refreshProfile();
    await _loadCareerPlan();
    await _loadEligibility();
  }

  /// Students: join the teacher's class with its code.
  Future<void> joinClass(String code) async {
    me = await api.joinClass(code);
    notifyListeners();
  }

  /// Teachers: load classes, profiles to check and alerts again.
  Future<void> refreshTeacher() async {
    final results = await Future.wait([
      api.teacherClasses(),
      api.profilesToCheck(),
      api.teacherAlerts(),
      api.teacherStudents(),
    ]);
    classes = results[0] as List<ClassData>;
    toCheck = results[1] as List<ProfileReviewData>;
    alerts = results[2] as List<AlertData>;
    students = results[3] as List<ClassStudentData>;
    try {
      missionsToSign = await api.missionsToSign();
    } on ApiException {
      missionsToSign = const []; // a server without Village Missions yet: the rest still works
    }
    notifyListeners();
  }

  /// Approve a mission photo (Proof of Skill and money recorded) or ask for a new one with [note].
  Future<void> decideMission(String taskId, {required bool approve, String? note}) async {
    await api.decideMission(taskId, approve: approve, note: note);
    await refreshTeacher();
  }

  Future<void> createClass(String name, String institution) async {
    await api.createClass(name: name, institution: institution);
    await refreshTeacher();
  }

  /// Verify a student's profile, or ask for changes with [note].
  Future<void> checkProfile(String studentId, {required bool verify, String? note}) async {
    await api.checkProfile(studentId, verify: verify, note: note);
    await refreshTeacher();
  }

  Future<void> closeAlert(String alertId) async {
    await api.closeAlert(alertId);
    await refreshTeacher();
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
    classes = const [];
    toCheck = const [];
    alerts = const [];
    students = const [];
    missionsToSign = const [];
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
