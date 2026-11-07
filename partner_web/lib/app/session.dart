import 'dart:convert';

import 'package:flutter/widgets.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Server address: --dart-define=KAABIL_API=https://... at build time, editable on the login and settings pages.
const defaultServer = String.fromEnvironment('KAABIL_API', defaultValue: 'http://localhost:8000');

/// Roles that may use the partner portal. Students and teachers use the Kaabil app.
const portalRoles = {'partner', 'admin'};

/// Signed-in state + the API client. Persisted in browser storage so a refresh keeps you signed in.
class Session extends ChangeNotifier {
  Session(this._prefs)
      : api = KaabilApi(baseUrl: _prefs.getString(_kServer) ?? defaultServer, token: _prefs.getString(_kToken)) {
    final saved = _prefs.getString(_kUser);
    if (saved != null && api.token != null) {
      try {
        user = UserInfo.fromJson(jsonDecode(saved) as Map<String, dynamic>);
      } on Object {
        api.token = null;
      }
    }
  }

  static const _kServer = 'kaabil.server';
  static const _kToken = 'kaabil.token';
  static const _kUser = 'kaabil.user';

  final SharedPreferences _prefs;
  final KaabilApi api;
  UserInfo? user;

  bool get signedIn => user != null && api.token != null;
  bool get isAdmin => user?.isAdmin ?? false;
  String get server => api.baseUrl;

  /// Server-defined capability check (what this account type may do).
  bool can(String capability) => user?.can(capability) ?? false;

  // ---------------------------------------------------------------- NGO outreach camp tally (this browser tab only)

  int campScreened = 0;
  int campEligible = 0;
  int campValueInr = 0;

  void addToCamp({required int eligible, required int valueInr}) {
    campScreened += 1;
    campEligible += eligible;
    campValueInr += valueInr;
    notifyListeners();
  }

  void resetCamp() {
    campScreened = campEligible = campValueInr = 0;
    notifyListeners();
  }

  Future<void> setServer(String url) async {
    api.baseUrl = url.trim();
    await _prefs.setString(_kServer, api.baseUrl);
    notifyListeners();
  }

  Future<void> signIn(AuthResult result) async {
    api.token = result.token;
    user = result.user;
    await _prefs.setString(_kToken, result.token);
    await _prefs.setString(_kUser, jsonEncode(result.user.toJson()));
    notifyListeners();
  }

  Future<void> signOut() async {
    api.token = null;
    user = null;
    await _prefs.remove(_kToken);
    await _prefs.remove(_kUser);
    notifyListeners();
  }

  /// Re-checks a saved session against the server; signs out if the token expired.
  Future<void> revalidate() async {
    if (!signedIn) return;
    try {
      user = await api.me();
      notifyListeners();
    } on ApiException catch (e) {
      if (e.status == 401) await signOut();
    }
  }
}

class SessionScope extends InheritedNotifier<Session> {
  const SessionScope({super.key, required Session session, required super.child}) : super(notifier: session);

  static Session of(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<SessionScope>()!.notifier!;
}

extension SessionContext on BuildContext {
  Session get session => SessionScope.of(this);
  KaabilApi get api => SessionScope.of(this).api;
}
