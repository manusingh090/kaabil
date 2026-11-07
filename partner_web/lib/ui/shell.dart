import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../app/session.dart';

class NavItem {
  const NavItem(this.path, this.label, this.icon, this.selectedIcon, {this.adminOnly = false});

  final String path;
  final String label;
  final IconData icon;
  final IconData selectedIcon;
  final bool adminOnly;
}

const navItems = [
  NavItem('/', 'Dashboard', Icons.space_dashboard_outlined, Icons.space_dashboard),
  NavItem('/missions', 'Gaon Missions', Icons.assignment_outlined, Icons.assignment),
  NavItem('/listings', 'Openings', Icons.work_outline, Icons.work),
  NavItem('/eligibility', 'Scheme checker', Icons.fact_check_outlined, Icons.fact_check),
  NavItem('/verify', 'Verify credential', Icons.verified_outlined, Icons.verified),
  NavItem('/catalog', 'Catalog', Icons.menu_book_outlined, Icons.menu_book),
  NavItem('/data', 'Suggest a fix', Icons.edit_note_outlined, Icons.edit_note),
  NavItem('/admin/review', 'Review queue', Icons.rule_outlined, Icons.rule, adminOnly: true),
  NavItem('/admin/tools', 'Admin tools', Icons.admin_panel_settings_outlined, Icons.admin_panel_settings, adminOnly: true),
  NavItem('/settings', 'Settings', Icons.settings_outlined, Icons.settings),
];

/// Navigation rail on wide screens, drawer on phones/tablets.
class AppShell extends StatelessWidget {
  const AppShell({super.key, required this.location, required this.child});

  final String location;
  final Widget child;

  List<NavItem> _items(Session s) => [for (final i in navItems) if (!i.adminOnly || s.isAdmin) i];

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
    final items = _items(session);
    final selected = _selected(items);
    final width = MediaQuery.sizeOf(context).width;
    final scheme = Theme.of(context).colorScheme;

    if (width >= 900) {
      return Scaffold(
        body: Row(children: [
          NavigationRail(
            extended: width >= 1240,
            minExtendedWidth: 232,
            selectedIndex: selected,
            onDestinationSelected: (i) => context.go(items[i].path),
            leading: Padding(padding: const EdgeInsets.fromLTRB(8, 12, 8, 20), child: _Brand(compact: width < 1240)),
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
      appBar: AppBar(title: const _Brand(compact: false), backgroundColor: scheme.surfaceContainerLowest),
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

class _Brand extends StatelessWidget {
  const _Brand({required this.compact});

  final bool compact;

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
        Text('Partner portal', style: TextStyle(fontSize: 12, color: scheme.onSurfaceVariant)),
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
    final initial = (user.name.isNotEmpty ? user.name[0] : '?').toUpperCase();
    final avatar = CircleAvatar(radius: 18, child: Text(initial));
    final signOut = IconButton(
      tooltip: 'Sign out',
      icon: const Icon(Icons.logout),
      onPressed: () => session.signOut(),
    );
    if (compact) return Column(mainAxisSize: MainAxisSize.min, children: [avatar, signOut]);
    return SizedBox(
      width: 210,
      child: Row(children: [
        avatar,
        const SizedBox(width: 10),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(user.name, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w600)),
            Text(user.isAdmin ? 'District admin' : 'Partner', style: TextStyle(fontSize: 12, color: Theme.of(context).colorScheme.onSurfaceVariant)),
          ]),
        ),
        signOut,
      ]),
    );
  }
}
