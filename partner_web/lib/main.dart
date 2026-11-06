import 'package:flutter/material.dart';

void main() => runApp(const PartnerPortal());

class PartnerPortal extends StatelessWidget {
  const PartnerPortal({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Kaabil Partner Portal',
      theme: ThemeData(colorSchemeSeed: const Color(0xFF0B3A8F), useMaterial3: true),
      home: Scaffold(
        appBar: AppBar(title: const Text('Kaabil Partner Portal')),
        body: const Center(child: Text('Post missions and listings (workstream E, day 2-3)')),
      ),
    );
  }
}
