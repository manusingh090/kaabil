// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../pages/admin_pages.dart';
import '../pages/catalog_page.dart';
import '../pages/dashboard_page.dart';
import '../pages/data_change_page.dart';
import '../pages/eligibility_page.dart';
import '../pages/listings_pages.dart';
import '../pages/login_page.dart';
import '../pages/missions_pages.dart';
import '../pages/settings_page.dart';
import '../pages/talent_page.dart';
import '../pages/verify_page.dart';
import '../ui/shell.dart';
import 'session.dart';

const _public = {'/login', '/check'};

GoRouter buildRouter(Session session) {
  return GoRouter(
    refreshListenable: session,
    initialLocation: '/',
    redirect: (context, state) {
      final loc = state.matchedLocation;
      if (!session.signedIn) return _public.contains(loc) ? null : '/login';
      if (loc == '/login') return '/';
      // Each organisation type only reaches the areas its capabilities allow (the server enforces the same).
      for (final entry in routeCapabilities.entries) {
        if ((loc == entry.key || loc.startsWith('${entry.key}/')) && !session.can(entry.value)) return '/';
      }
      return null;
    },
    routes: [
      GoRoute(path: '/login', builder: (_, _) => const LoginPage()),
      // Public credential check (no login), e.g. for an employer scanning a student's QR code.
      GoRoute(path: '/check', builder: (_, state) => PublicVerifyPage(initial: state.uri.queryParameters['id'])),
      ShellRoute(
        builder: (context, state, child) => AppShell(location: state.matchedLocation, child: child),
        routes: [
          GoRoute(path: '/', builder: (_, _) => const DashboardPage()),
          GoRoute(path: '/missions', builder: (_, _) => const MissionsPage()),
          GoRoute(path: '/missions/new', builder: (_, s) => NewMissionPage(templateId: s.uri.queryParameters['template'])),
          GoRoute(path: '/missions/:id', builder: (_, s) => MissionDetailPage(id: s.pathParameters['id']!)),
          GoRoute(path: '/listings', builder: (_, _) => const ListingsPage()),
          GoRoute(path: '/listings/new', builder: (_, _) => const NewListingPage()),
          GoRoute(path: '/listings/:id', builder: (_, s) => ListingDetailPage(id: s.pathParameters['id']!)),
          GoRoute(path: '/eligibility', builder: (_, _) => const EligibilityPage()),
          GoRoute(path: '/verify', builder: (_, state) => VerifyPage(initial: state.uri.queryParameters['id'])),
          GoRoute(path: '/catalog', builder: (_, _) => const CatalogPage()),
          GoRoute(path: '/talent', builder: (_, _) => const TalentPoolPage()),
          GoRoute(path: '/data', builder: (_, _) => const DataChangePage()),
          GoRoute(path: '/admin/review', builder: (_, _) => const ReviewQueuePage()),
          GoRoute(path: '/admin/tools', builder: (_, _) => const AdminToolsPage()),
          GoRoute(path: '/settings', builder: (_, _) => const SettingsPage()),
        ],
      ),
    ],
    errorBuilder: (context, state) => Scaffold(
      body: Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          const Text('Page not found'),
          TextButton(onPressed: () => context.go('/'), child: const Text('Go to dashboard')),
        ]),
      ),
    ),
  );
}
