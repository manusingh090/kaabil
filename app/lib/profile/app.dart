// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';

import 'ui.dart';
import 'screens/home_screen.dart';
import 'screens/jobs_screen.dart';
import 'screens/login_screen.dart';
import 'screens/mentor_screens.dart';
import 'state.dart';

/// Gives every screen the shared [ProfileState] and rebuilds them when it changes.
class ProfileScope extends InheritedNotifier<ProfileState> {
  const ProfileScope({super.key, required ProfileState state, required super.child}) : super(notifier: state);

  static ProfileState of(BuildContext context) => context.dependOnInheritedWidgetOfExactType<ProfileScope>()!.notifier!;
}

extension ProfileContext on BuildContext {
  ProfileState get profileState => ProfileScope.of(this);
}

/// The minimal Kaabil app: students (Know me, profile, Kaabil Card, Plan my path, Find money, Village
/// Missions, modules) and mentors (groups, chats, missions to sign, jobs to refer to, modules to sell).
/// The login role picks the view. The mentor view replaced the teacher view on 2026-11-28.
class ProfileApp extends StatelessWidget {
  const ProfileApp({super.key, required this.state});

  final ProfileState state;

  @override
  Widget build(BuildContext context) => ProfileScope(
    state: state,
    child: MaterialApp(title: 'Kaabil', debugShowCheckedModeBanner: false, theme: profileTheme(), home: const _Gate()),
  );
}

class _Gate extends StatelessWidget {
  const _Gate();

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    if (!app.ready) return const Scaffold(body: Center(child: CircularProgressIndicator()));
    if (!app.signedIn) return const LoginScreen();
    if (app.me?.isEmployer == true) return const JobsScreen(employer: true);
    if (app.isMentor) return const MentorHomeScreen();
    return const HomeScreen();
  }
}
