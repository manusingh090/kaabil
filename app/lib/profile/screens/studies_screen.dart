// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/theme.dart';
import '../app.dart';
import '../state.dart';
import '../ui.dart';

/// The level names in the student's language.
String levelName(ProfileState app, String level) => switch (level) {
  'school' => app.l('School', 'स्कूल', 'शाळा'),
  'iti' => 'ITI',
  'diploma' => app.l('Diploma', 'डिप्लोमा', 'डिप्लोमा'),
  'ug' => app.l('Graduation', 'स्नातक', 'पदवी'),
  'pg' => app.l('Post-graduation', 'स्नातकोत्तर', 'पदव्युत्तर'),
  _ => level,
};

/// "Class 10" or "B.Com · Year 2", in the student's language; null when nothing is known.
String? studiesLine(ProfileState app, Studies s) {
  if (s.classLevel != null) return '${app.l('Class', 'कक्षा', 'इयत्ता')} ${s.classLevel}';
  final name = s.courseName ?? (s.courseLevel == null ? null : levelName(app, s.courseLevel!));
  if (name == null) return null;
  return s.yearOfStudy == null ? name : '$name · ${app.l('Year', 'वर्ष', 'वर्ष')} ${s.yearOfStudy}';
}

String? placeLine(Studies s) {
  final parts = [s.district, s.state].whereType<String>();
  return parts.isEmpty ? null : parts.join(', ');
}

/// Edit class or course and place. Asked first in "Know me"; shown on the Kaabil Card.
class StudiesScreen extends StatefulWidget {
  const StudiesScreen({super.key, required this.initial});

  /// What the profile has now.
  final Studies initial;

  @override
  State<StudiesScreen> createState() => _StudiesScreenState();
}

class _StudiesScreenState extends State<StudiesScreen> {
  String? _level;
  int? _class;
  int? _year;
  final _course = TextEditingController();
  final _district = TextEditingController();
  final _state = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    final s = widget.initial;
    _level = s.courseLevel ?? (s.classLevel != null ? 'school' : null);
    _class = s.classLevel;
    _year = s.yearOfStudy;
    _course.text = s.courseName ?? '';
    _district.text = s.district ?? '';
    _state.text = s.state ?? '';
  }

  @override
  void dispose() {
    for (final c in [_course, _district, _state]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    final app = context.profileState;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await app.saveStudies(
        Studies(
          courseLevel: _level,
          classLevel: _class,
          courseName: _course.text,
          yearOfStudy: _year,
          district: _district.text,
          state: _state.text,
        ),
      );
      if (mounted) Navigator.of(context).pop();
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Widget _label(String text) => Padding(
    padding: const EdgeInsets.only(top: 18, bottom: 8),
    child: Text(
      text,
      style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700, color: K.muted),
    ),
  );

  Widget _choices<T>(List<T> values, T? selected, String Function(T) label, void Function(T) pick, String keyPrefix) =>
      Wrap(
        spacing: 8,
        runSpacing: 8,
        children: [
          for (final v in values)
            ChoiceChip(
              key: Key('$keyPrefix-$v'),
              label: Text(label(v)),
              selected: selected == v,
              onSelected: _busy ? null : (_) => setState(() => pick(v)),
            ),
        ],
      );

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final school = _level == 'school';
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: ListView(
              padding: const EdgeInsets.only(bottom: 24),
              children: [
                const ScreenHeader(en: 'My studies', hi: 'मेरी पढ़ाई', mr: 'माझे शिक्षण'),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      _label(app.l('What do you study?', 'आप क्या पढ़ते हैं?', 'तुम्ही काय शिकता?')),
                      _choices<String>(Studies.levels, _level, (v) => levelName(app, v), (v) => _level = v, 'level'),
                      if (school) ...[
                        _label(app.l('Class', 'कक्षा', 'इयत्ता')),
                        _choices<int>([9, 10, 11, 12], _class, (v) => '$v', (v) => _class = v, 'class'),
                      ] else if (_level != null) ...[
                        const SizedBox(height: 18),
                        TextField(
                          key: const Key('course-name'),
                          controller: _course,
                          maxLength: 80,
                          decoration: InputDecoration(
                            labelText: app.l('Course name', 'कोर्स का नाम', 'अभ्यासक्रमाचे नाव'),
                            hintText: 'B.Com, ITI Electrician',
                          ),
                        ),
                        _label(app.l('Year', 'वर्ष', 'वर्ष')),
                        _choices<int>([1, 2, 3, 4, 5, 6], _year, (v) => '$v', (v) => _year = v, 'year'),
                      ],
                      const SizedBox(height: 18),
                      TextField(
                        key: const Key('district'),
                        controller: _district,
                        maxLength: 60,
                        decoration: InputDecoration(labelText: app.l('District', 'ज़िला', 'जिल्हा')),
                      ),
                      const SizedBox(height: 8),
                      TextField(
                        key: const Key('state'),
                        controller: _state,
                        maxLength: 60,
                        decoration: InputDecoration(labelText: app.l('State', 'राज्य', 'राज्य')),
                      ),
                      const SizedBox(height: 8),
                      Text(
                        app.l(
                          'This shows on your Kaabil Card, so your teacher checks it again.',
                          'यह आपके काबिल कार्ड पर दिखता है, इसलिए टीचर इसे फिर से जाँचेंगे।',
                          'हे तुमच्या काबिल कार्डवर दिसते, म्हणून शिक्षक ते पुन्हा तपासतील.',
                        ),
                        style: const TextStyle(color: K.muted),
                      ),
                      if (_error != null) ...[
                        const SizedBox(height: 12),
                        Text(
                          _error!,
                          key: const Key('studies-error'),
                          style: const TextStyle(color: K.red),
                        ),
                      ],
                      const SizedBox(height: 16),
                      FilledButton(
                        key: const Key('save-studies'),
                        onPressed: _busy ? null : _save,
                        child: Text(app.l('Save', 'सेव करें', 'सेव्ह करा')),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
