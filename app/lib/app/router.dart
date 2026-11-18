// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../features/auth/login_screen.dart';
import '../features/auth/settings_screen.dart';
import '../features/auth/welcome_screen.dart';
import '../features/discover/home_screen.dart';
import '../features/discover/kaabil_card_screen.dart';
import '../features/discover/kahani_screen.dart';
import '../features/future_self/career_gps_screen.dart';
import '../features/haq/haq_screen.dart';
import '../features/missions/mission_detail_screen.dart';
import '../features/missions/missions_screen.dart';
import '../features/teacher/teacher_screen.dart';
import '../features/wallet/wallet_screen.dart';
import '../ui/widgets.dart';
import 'state.dart';

/// Screens a teacher may open (everything else goes to teacher mode).
const _teacherRoutes = {'/teacher', '/settings'};

GoRouter buildRouter(AppState app) => GoRouter(
  refreshListenable: app,
  redirect: (context, state) {
    final loc = state.matchedLocation;
    if (!app.signedIn) return loc == '/login' ? null : '/login';
    if (!app.onboarded) return loc == '/welcome' ? null : '/welcome';
    if (loc == '/login' || loc == '/welcome') return app.isTeacher ? '/teacher' : '/';
    if (app.isTeacher && !_teacherRoutes.contains(loc)) return '/teacher';
    if (!app.isTeacher && loc == '/teacher') return '/';
    return null;
  },
  routes: [
    GoRoute(path: '/login', builder: (_, __) => const LoginScreen()),
    GoRoute(path: '/welcome', builder: (_, __) => const WelcomeScreen()),
    ShellRoute(
      builder: (context, state, child) => Scaffold(
        body: child,
        bottomNavigationBar: KBottomBar(location: state.matchedLocation),
      ),
      routes: [
        GoRoute(
          path: '/',
          pageBuilder: (_, __) => const NoTransitionPage(child: HomeScreen()),
        ),
        GoRoute(
          path: '/path',
          pageBuilder: (_, __) => const NoTransitionPage(child: CareerGpsScreen()),
        ),
        GoRoute(
          path: '/money',
          pageBuilder: (_, __) => const NoTransitionPage(child: HaqScreen()),
        ),
        GoRoute(
          path: '/missions',
          pageBuilder: (_, __) => const NoTransitionPage(child: MissionsScreen()),
        ),
      ],
    ),
    GoRoute(path: '/kahani', builder: (_, __) => const KahaniScreen()),
    GoRoute(path: '/card', builder: (_, __) => const KaabilCardScreen()),
    GoRoute(path: '/wallet', builder: (_, __) => const WalletScreen()),
    GoRoute(
      path: '/missions/:id',
      builder: (_, s) => MissionDetailScreen(missionId: s.pathParameters['id']!),
    ),
    GoRoute(path: '/teacher', builder: (_, __) => const TeacherScreen()),
    GoRoute(path: '/settings', builder: (_, __) => const SettingsScreen()),
  ],
);
