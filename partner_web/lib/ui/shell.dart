// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../app/session.dart';

class NavItem {
  const NavItem(this.path, this.label, this.icon, this.selectedIcon);

  final String path;
  final String label;
  final IconData icon;
  final IconData selectedIcon;
}

/// Capability each route needs (server-enforced too). Routes not listed are open to every portal user.
const routeCapabilities = {
  '/missions': Caps.postMissions,
  '/listings': Caps.postListings,
  '/eligibility': Caps.schemeChecker,
  '/talent': Caps.talentPool,
  '/verify': Caps.verifyCredentials,
  '/catalog': Caps.catalog,
  '/data': Caps.suggestFix,
  '/admin/review': Caps.reviewChanges,
  '/admin/tools': Caps.adminTools,
};

const _dashboard = NavItem('/', 'Dashboard', Icons.space_dashboard_outlined, Icons.space_dashboard);
const _settings = NavItem('/settings', 'Settings', Icons.settings_outlined, Icons.settings);
const _catalog = NavItem('/catalog', 'Catalog', Icons.menu_book_outlined, Icons.menu_book);
const _fix = NavItem('/data', 'Suggest a fix', Icons.edit_note_outlined, Icons.edit_note);
const _verify = NavItem('/verify', 'Verify credential', Icons.verified_outlined, Icons.verified);
const _missions = NavItem('/missions', 'Gaon Missions', Icons.assignment_outlined, Icons.assignment);
const _openings = NavItem('/listings', 'Openings', Icons.work_outline, Icons.work);
const _schemes = NavItem('/eligibility', 'Scheme checker', Icons.fact_check_outlined, Icons.fact_check);
const _talent = NavItem('/talent', 'Talent pool', Icons.groups_2_outlined, Icons.groups_2);
const _review = NavItem('/admin/review', 'Review queue', Icons.rule_outlined, Icons.rule);
const _tools = NavItem('/admin/tools', 'Admin tools', Icons.admin_panel_settings_outlined, Icons.admin_panel_settings);

/// Each organisation sees its own work first, in its own words.
List<NavItem> navFor(UserInfo user) {
  final List<NavItem> ordered = switch ((user.role, user.partnerType)) {
    ('admin', _) => [_dashboard, _missions, _openings, _schemes, _talent, _verify, _catalog, _review, _tools],
    (_, 'panchayat') => [
        _dashboard,
        const NavItem('/missions', 'Village tasks', Icons.handyman_outlined, Icons.handyman),
        const NavItem('/eligibility', 'Scheme help', Icons.family_restroom_outlined, Icons.family_restroom),
        _verify,
        _catalog,
        _fix,
      ],
    (_, 'ngo') => [
        _dashboard,
        const NavItem('/eligibility', 'Outreach camp', Icons.campaign_outlined, Icons.campaign),
        _missions,
        const NavItem('/listings', 'Internships & openings', Icons.work_outline, Icons.work),
        _catalog,
        _fix,
        _verify,
      ],
    (_, 'employer') => [
        _dashboard,
        const NavItem('/listings', 'Openings', Icons.work_outline, Icons.work),
        _talent,
        const NavItem('/verify', 'Verify candidate', Icons.verified_user_outlined, Icons.verified_user),
        _catalog,
        _fix,
      ],
    _ => [_dashboard, _missions, _openings, _schemes, _verify, _catalog, _fix],
  };
  return [
    for (final item in ordered)
      if (routeCapabilities[item.path] == null || user.can(routeCapabilities[item.path]!)) item,
    _settings,
  ];
}

/// Navigation rail on wide screens, drawer on phones/tablets.
class AppShell extends StatelessWidget {
  const AppShell({super.key, required this.location, required this.child});

  final String location;
  final Widget child;

  int _selected(List<NavItem> items) {
    var best = 0;
    var bestLen = -1;
    for (var i = 0; i < items.length; i++) {
      final p = items[i].path;
      final match = p == '/' ? location == '/' : location == p || location.startsWith('$p/');
      if (match && p.length > bestLen) {
        best = i;
        bestLen = p.length;
      }
    }
    return best;
  }

  @override
  Widget build(BuildContext context) {
    final session = context.session;
    final user = session.user;
    // Signed out (e.g. the session expired): render nothing for the frame before the router redirects to /login,
    // so pages that assume a user are never built without one.
    if (user == null) return const SizedBox.shrink();
    final items = navFor(user);
    final selected = _selected(items);
    final width = MediaQuery.sizeOf(context).width;
    final scheme = Theme.of(context).colorScheme;

    if (width >= 900) {
      return Scaffold(
        body: Row(children: [
          NavigationRail(
            extended: width >= 1240,
            minExtendedWidth: 236,
            selectedIndex: selected,
            onDestinationSelected: (i) => context.go(items[i].path),
            leading: Padding(padding: const EdgeInsets.fromLTRB(8, 12, 8, 20), child: _Brand(compact: width < 1240, user: user)),
            trailing: Expanded(
              child: Align(
                alignment: Alignment.bottomCenter,
                child: Padding(padding: const EdgeInsets.only(bottom: 16), child: _UserBadge(compact: width < 1240)),
              ),
            ),
            destinations: [
              for (final i in items)
                NavigationRailDestination(icon: Icon(i.icon), selectedIcon: Icon(i.selectedIcon), label: Text(i.label)),
            ],
          ),
          VerticalDivider(width: 1, color: scheme.outlineVariant),
          Expanded(child: child),
        ]),
      );
    }

    return Scaffold(
      appBar: AppBar(title: _Brand(compact: false, user: user), backgroundColor: scheme.surfaceContainerLowest),
      drawer: NavigationDrawer(
        selectedIndex: selected,
        onDestinationSelected: (i) {
          Navigator.of(context).pop();
          context.go(items[i].path);
        },
        children: [
          const Padding(padding: EdgeInsets.fromLTRB(24, 20, 24, 12), child: _UserBadge(compact: false)),
          for (final i in items)
            NavigationDrawerDestination(icon: Icon(i.icon), selectedIcon: Icon(i.selectedIcon), label: Text(i.label)),
        ],
      ),
      body: child,
    );
  }
}

/// Accent colour per organisation type, so each portal feels like its own.
Color kindColor(UserInfo user, ColorScheme scheme) => switch ((user.role, user.partnerType)) {
      ('admin', _) => scheme.primary,
      (_, 'panchayat') => const Color(0xFF2E7D32),
      (_, 'ngo') => const Color(0xFF8E24AA),
      (_, 'employer') => const Color(0xFFE65100),
      _ => scheme.primary,
    };

class _Brand extends StatelessWidget {
  const _Brand({required this.compact, required this.user});

  final bool compact;
  final UserInfo user;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final mark = Container(
      width: 40,
      height: 40,
      decoration: BoxDecoration(color: scheme.primary, borderRadius: BorderRadius.circular(12)),
      alignment: Alignment.center,
      child: Text('क', style: TextStyle(color: scheme.onPrimary, fontSize: 22, fontWeight: FontWeight.w700)),
    );
    if (compact) return mark;
    return Row(mainAxisSize: MainAxisSize.min, children: [
      mark,
      const SizedBox(width: 12),
      Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
        Text('Kaabil', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 18, color: scheme.primary)),
        Text('${user.kindLabel} portal', style: TextStyle(fontSize: 12, color: kindColor(user, scheme), fontWeight: FontWeight.w600)),
      ]),
    ]);
  }
}

class _UserBadge extends StatelessWidget {
  const _UserBadge({required this.compact});

  final bool compact;

  @override
  Widget build(BuildContext context) {
    final session = context.session;
    final user = session.user;
    if (user == null) return const SizedBox.shrink();
    final scheme = Theme.of(context).colorScheme;
    final initial = (user.name.isNotEmpty ? user.name[0] : '?').toUpperCase();
    final color = kindColor(user, scheme);
    final avatar = CircleAvatar(radius: 18, backgroundColor: color.withValues(alpha: 0.15), child: Text(initial, style: TextStyle(color: color)));
    final signOut = IconButton(tooltip: 'Sign out', icon: const Icon(Icons.logout), onPressed: () => session.signOut());
    if (compact) return Column(mainAxisSize: MainAxisSize.min, children: [avatar, signOut]);
    return SizedBox(
      width: 214,
      child: Row(children: [
        avatar,
        const SizedBox(width: 10),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(user.name, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w600)),
            Text(user.kindLabel, style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant)),
          ]),
        ),
        signOut,
      ]),
    );
  }
}
