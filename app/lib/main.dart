import 'package:flutter/material.dart';

void main() => runApp(const KaabilApp());

class KaabilApp extends StatelessWidget {
  const KaabilApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Kaabil',
      theme: ThemeData(colorSchemeSeed: const Color(0xFF0B3A8F), useMaterial3: true),
      home: const HomeScreen(),
    );
  }
}

/// Three voice buttons. Each feature lives under lib/features/.
class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  static const _actions = ['Know me', 'Plan my path', 'Find money'];

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Kaabil')),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            for (final label in _actions)
              Padding(
                padding: const EdgeInsets.only(bottom: 16),
                child: FilledButton.icon(
                  onPressed: () {},
                  icon: const Icon(Icons.mic),
                  label: Padding(
                    padding: const EdgeInsets.symmetric(vertical: 20),
                    child: Text(label, style: const TextStyle(fontSize: 20)),
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}
