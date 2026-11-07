import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../platform/db/offline_client.dart';
import '../platform/sync/outbox.dart';
import '../platform/voice/voice.dart';

const _defineApi = String.fromEnvironment('KAABIL_API');

/// Where the API lives by default: the --dart-define, else this machine (web) or the Android emulator's host alias.
String defaultServer() {
  if (_defineApi.isNotEmpty) return _defineApi;
  if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) return 'http://10.0.2.2:8000';
  return 'http://localhost:8000';
}

/// Everything the app shares: who is signed in, the language, the network, the outbox and small on-phone memory.
class AppState extends ChangeNotifier {
  AppState(this._prefs, {OfflineClient Function(AppState state)? client}) {
    _client = client?.call(this) ?? OfflineClient(_prefs, onNetwork: _onNetwork, forceOffline: () => forceOffline);
    api = KaabilApi(baseUrl: _prefs.getString(_kServer) ?? defaultServer(), token: _prefs.getString(_kToken), client: _client);
    outbox = Outbox(_prefs);
    final raw = _prefs.getString(_kUser);
    if (raw != null && api.token != null) {
      try {
        user = UserInfo.fromJson(jsonDecode(raw) as Json);
      } catch (_) {
        api.token = null;
      }
    }
    lang = _prefs.getString(_kLang) ?? user?.lang ?? 'hi';
    forceOffline = _prefs.getBool(_kForceOffline) ?? false;
    if (forceOffline) online = false;
  }

  static const _kServer = 'kaabil.server';
  static const _kToken = 'kaabil.token';
  static const _kUser = 'kaabil.user';
  static const _kLang = 'kaabil.lang';
  static const _kForceOffline = 'kaabil.force_offline';

  final SharedPreferences _prefs;
  late final OfflineClient _client;
  late final KaabilApi api;
  late final Outbox outbox;
  // Created on first use, so screens that never record never touch the microphone plugin.
  VoiceRecorder? _recorder;
  Speaker? _speaker;
  VoiceRecorder get recorder => _recorder ??= VoiceRecorder();
  Speaker get speaker => _speaker ??= Speaker();

  UserInfo? user;
  bool get signedIn => user != null && api.token != null;
  bool get isTeacher => user?.role == 'teacher';

  // ---------------------------------------------------------------- language

  /// "hi" or "en". Labels show the chosen language first and the other second.
  late String lang;
  bool get hindi => lang != 'en';

  /// Pick the string for the current language.
  String t(String hi, String en) => hindi ? hi : en;

  /// "primary · secondary", the bilingual label style of the design.
  String bi(String hi, String en) => hindi ? '$hi · $en' : '$en · $hi';

  Future<void> setLang(String value) async {
    lang = value;
    await _prefs.setString(_kLang, value);
    notifyListeners();
    if (signedIn) {
      try {
        user = await api.updateMe(lang: value);
        await _saveUser();
      } on ApiException catch (_) {
        // Saved on the phone; the server copy updates next time.
      }
    }
  }

  void say(String text) => speaker.say(text, lang: lang);

  // ---------------------------------------------------------------- network

  bool online = true;

  /// True for a few seconds after the connection comes back (the green banner).
  bool backOnline = false;
  late bool forceOffline;
  Timer? _greenTimer;
  Timer? _probe;

  void _onNetwork(bool reachable) {
    if (reachable == online) return;
    online = reachable;
    _greenTimer?.cancel();
    backOnline = reachable;
    if (reachable) {
      _greenTimer = Timer(const Duration(milliseconds: 4500), () {
        backOnline = false;
        notifyListeners();
      });
      unawaited(sync());
    }
    // Called from inside a request, which may run during a build.
    WidgetsBinding.instance.addPostFrameCallback((_) => notifyListeners());
    WidgetsBinding.instance.ensureVisualUpdate();
  }

  /// Checks the server every 20 s while offline (and every 2 min otherwise), so the banners stay true.
  void startNetworkProbe() {
    _probe?.cancel();
    _probe = Timer.periodic(const Duration(seconds: 20), (t) {
      if (online && t.tick % 6 != 0) return;
      unawaited(api.health().then((_) {}, onError: (_) {}));
    });
    unawaited(api.health().then((_) {}, onError: (_) {}));
  }

  Future<void> setForceOffline(bool value) async {
    forceOffline = value;
    await _prefs.setBool(_kForceOffline, value);
    if (value) {
      _onNetwork(false);
    } else {
      unawaited(api.health().then((_) {}, onError: (_) {}));
    }
    notifyListeners();
  }

  /// Sends the outbox. Returns how many items went.
  Future<int> sync() async {
    if (!signedIn) return 0;
    final sent = await outbox.flush(api);
    if (sent > 0 || outbox.failed.isNotEmpty) notifyListeners();
    return sent;
  }

  Future<void> queue(OutboxJob job) async {
    await outbox.add(job);
    notifyListeners();
    unawaited(sync());
  }

  Future<void> dropJob(String id) async {
    await outbox.remove(id);
    notifyListeners();
  }

  /// Saves a fact (Haq answer, class, ...) through the outbox, so it also works offline.
  Future<void> saveFacts(Json facts) => queue(
    OutboxJob(
      id: newUuid(),
      kind: 'event',
      data: {
        'type': 'profile.facts_updated',
        'payload': {'facts': facts},
        'title': 'Profile answers',
      },
      createdAt: DateTime.now(),
    ),
  );

  // ---------------------------------------------------------------- server and auth

  String get server => api.baseUrl;

  Future<void> setServer(String url) async {
    api.baseUrl = url.trim();
    await _prefs.setString(_kServer, api.baseUrl);
    notifyListeners();
  }

  Future<bool> signIn(String phone, String code, {Json signup = const {}}) async {
    final result = await api.verifyOtp(phone, code, signup: signup);
    if (result.user.role != 'student' && result.user.role != 'teacher') {
      throw ApiException(403, 'wrong_app', 'This app is for students and teachers. Partners use the Kaabil Partner Portal.');
    }
    api.token = result.token;
    user = result.user;
    await _prefs.setString(_kToken, result.token);
    await _saveUser();
    if (!result.isNew) await markOnboarded();
    lang = result.user.lang == 'en' ? 'en' : 'hi';
    await _prefs.setString(_kLang, lang);
    notifyListeners();
    unawaited(sync());
    return result.isNew;
  }

  Future<void> _saveUser() async {
    if (user != null) await _prefs.setString(_kUser, jsonEncode(user!.toJson()));
  }

  Future<void> refreshMe() async {
    try {
      user = await api.me();
      await _saveUser();
      notifyListeners();
    } on ApiException catch (e) {
      if (e.status == 401) await signOut();
    }
  }

  Future<void> updateUser(UserInfo next) async {
    user = next;
    await _saveUser();
    notifyListeners();
  }

  /// True once the welcome steps (name, class, consent) are done on this phone, or the account already existed.
  bool get onboarded => user != null && (_prefs.getBool('kaabil.onboarded.${user!.id}') ?? false);

  Future<void> markOnboarded() async {
    if (user == null) return;
    await _prefs.setBool('kaabil.onboarded.${user!.id}', true);
    notifyListeners();
  }

  /// Clears the account, saved answers and the outbox from this phone.
  Future<void> signOut() async {
    api.token = null;
    user = null;
    await _prefs.remove(_kToken);
    await _prefs.remove(_kUser);
    await _prefs.remove(_kKahani);
    await outbox.clear();
    await _client.clear();
    await _speaker?.stop();
    notifyListeners();
  }

  // ---------------------------------------------------------------- small on-phone memory

  /// Missions the student said yes to ("Accept"), before sending any evidence.
  Set<String> get acceptedMissions => (_prefs.getStringList('kaabil.accepted') ?? const []).toSet();

  Future<void> setAccepted(String missionId, bool accepted) async {
    final s = acceptedMissions;
    accepted ? s.add(missionId) : s.remove(missionId);
    await _prefs.setStringList('kaabil.accepted', s.toList());
    notifyListeners();
  }

  /// Plan tasks the student ticked off ("planId:week:task").
  Set<String> get doneTasks => (_prefs.getStringList('kaabil.plan_done') ?? const []).toSet();

  Future<void> toggleTask(String key) async {
    final s = doneTasks;
    s.contains(key) ? s.remove(key) : s.add(key);
    await _prefs.setStringList('kaabil.plan_done', s.toList());
    notifyListeners();
  }

  static const _kKahani = 'kaabil.kahani';

  /// An unfinished Kahani conversation, so a student can stop and continue later.
  List<KahaniTurn> get kahaniDraft {
    final raw = _prefs.getString(_kKahani);
    if (raw == null) return const [];
    try {
      return (jsonDecode(raw) as List).map((t) => KahaniTurn.fromJson(t as Json)).toList();
    } catch (_) {
      return const [];
    }
  }

  Future<void> saveKahaniDraft(List<KahaniTurn> turns) async {
    if (turns.isEmpty) {
      await _prefs.remove(_kKahani);
    } else {
      await _prefs.setString(_kKahani, jsonEncode(turns.map((t) => t.toJson()).toList()));
    }
  }

  @override
  void dispose() {
    _probe?.cancel();
    _greenTimer?.cancel();
    _recorder?.dispose();
    super.dispose();
  }
}

/// Puts [AppState] in the tree; widgets rebuild when it changes.
class AppScope extends InheritedNotifier<AppState> {
  const AppScope({super.key, required AppState state, required super.child}) : super(notifier: state);

  static AppState of(BuildContext context) => context.dependOnInheritedWidgetOfExactType<AppScope>()!.notifier!;

  /// Without subscribing (for callbacks).
  static AppState read(BuildContext context) => context.getInheritedWidgetOfExactType<AppScope>()!.notifier!;
}

extension AppContext on BuildContext {
  AppState get app => AppScope.of(this);
  AppState get appRead => AppScope.read(this);
  KaabilApi get api => AppScope.read(this).api;
}

/// For State classes that need [AppState] in dispose(), where looking it up through the context is not allowed.
mixin AppStateRef<T extends StatefulWidget> on State<T> {
  late AppState appState;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    appState = AppScope.read(context);
  }
}
