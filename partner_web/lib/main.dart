// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'app/router.dart';
import 'app/session.dart';
import 'app/theme.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  // Default hash URLs (#/missions) so refresh and deep links work on any static host.
  final session = Session(await SharedPreferences.getInstance());
  runApp(PartnerPortal(session: session));
  session.revalidate();
}

/// Kaabil partner portal: panchayats, NGOs and employers post Gaon Missions and openings; district admins review
/// data and run the district. Talks to the same FastAPI server as the student app (infra/openapi.yaml).
class PartnerPortal extends StatefulWidget {
  const PartnerPortal({super.key, required this.session});

  final Session session;

  @override
  State<PartnerPortal> createState() => _PartnerPortalState();
}

class _PartnerPortalState extends State<PartnerPortal> {
  late final GoRouter _router = buildRouter(widget.session);

  @override
  Widget build(BuildContext context) {
    return SessionScope(
      session: widget.session,
      child: MaterialApp.router(
        title: 'Kaabil Partner Portal',
        debugShowCheckedModeBanner: false,
        theme: buildTheme(Brightness.light),
        darkTheme: buildTheme(Brightness.dark),
        routerConfig: _router,
      ),
    );
  }
}
