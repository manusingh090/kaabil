// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'app/router.dart';
import 'app/state.dart';
import 'app/theme.dart';
import 'ui/widgets.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final app = AppState(await SharedPreferences.getInstance())..startNetworkProbe();
  runApp(KaabilApp(state: app));
}

/// Kaabil student and teacher app: voice-first, bilingual, works offline.
class KaabilApp extends StatefulWidget {
  const KaabilApp({super.key, required this.state});

  final AppState state;

  @override
  State<KaabilApp> createState() => _KaabilAppState();
}

class _KaabilAppState extends State<KaabilApp> {
  late final GoRouter _router = buildRouter(widget.state);

  @override
  void dispose() {
    _router.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AppScope(
    state: widget.state,
    child: MaterialApp.router(
      title: 'Kaabil',
      debugShowCheckedModeBanner: false,
      theme: kaabilTheme(),
      routerConfig: _router,
      builder: (context, child) => Stack(
        children: [
          child ?? const SizedBox.shrink(),
          const Positioned(top: 0, left: 0, right: 0, child: SafeArea(bottom: false, child: NetworkBanner())),
        ],
      ),
    ),
  );
}
