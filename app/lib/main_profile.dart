// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'profile/app.dart';
import 'profile/state.dart';

/// Entry point of the minimal profile app:
///   flutter run -d chrome -t lib/main_profile.dart --dart-define=KAABIL_API=http://localhost:8000
/// The earlier full app still starts from lib/main.dart.
Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final state = ProfileState(await SharedPreferences.getInstance());
  runApp(ProfileApp(state: state));
  await state.restore();
}
