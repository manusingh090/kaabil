// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/state.dart';
import '../../app/theme.dart';
import '../../ui/widgets.dart';

/// First run on a new account: name, class, date of birth, district and consent.
class WelcomeScreen extends StatefulWidget {
  const WelcomeScreen({super.key});

  @override
  State<WelcomeScreen> createState() => _WelcomeScreenState();
}

class _WelcomeScreenState extends State<WelcomeScreen> {
  late final _name = TextEditingController(text: context.appRead.user?.name ?? '');
  late final _district = TextEditingController(text: context.appRead.user?.district ?? '');
  int? _grade;
  DateTime? _dob;
  bool _appUse = true;
  bool _voice = true;
  bool _guardian = false;
  bool _busy = false;
  String? _error;

  bool get _minor {
    final d = _dob;
    if (d == null) return true;
    final now = DateTime.now();
    final age = now.year - d.year - ((now.month < d.month || (now.month == d.month && now.day < d.day)) ? 1 : 0);
    return age < 18;
  }

  Future<void> _pickDob() async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: _dob ?? DateTime(now.year - 15),
      firstDate: DateTime(now.year - 30),
      lastDate: DateTime(now.year - 8),
      initialDatePickerMode: DatePickerMode.year,
    );
    if (picked != null) setState(() => _dob = picked);
  }

  Future<void> _save() async {
    final app = context.appRead;
    final teacher = app.isTeacher;
    if (_name.text.trim().isEmpty) return setState(() => _error = app.t('अपना नाम लिखें', 'Please write your name'));
    if (!teacher && _grade == null) return setState(() => _error = app.t('अपनी कक्षा चुनें', 'Please pick your class'));
    if (!_appUse) return setState(() => _error = app.t('ऐप चलाने के लिए सहमति ज़रूरी है', 'Consent is needed to use the app'));
    if (!teacher && _minor && !_guardian) {
      return setState(
        () =>
            _error = app.t('18 से कम उम्र: माता-पिता या अभिभावक की सहमति चाहिए', 'Under 18: a parent or guardian needs to agree'),
      );
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final dob = _dob == null
          ? null
          : '${_dob!.year}-${_dob!.month.toString().padLeft(2, '0')}-${_dob!.day.toString().padLeft(2, '0')}';
      final user = await app.api.updateMe(
        name: _name.text.trim(),
        district: _district.text.trim().isEmpty ? null : _district.text.trim(),
        dob: dob,
      );
      if (!teacher) await app.api.updateProfile(facts: {'class': _grade});
      await app.api.grantConsent('app_use', grantedBy: !teacher && _minor ? 'guardian' : 'self');
      if (_voice) await app.api.grantConsent('voice', grantedBy: !teacher && _minor ? 'guardian' : 'self');
      if (!teacher && _minor) await app.api.grantConsent('guardian', grantedBy: 'guardian');
      await app.updateUser(user);
      await app.markOnboarded();
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final teacher = app.isTeacher;
    return Scaffold(
      body: SafeArea(
        child: PhoneColumn(
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
            children: [
              Text(app.t('स्वागत है!', 'Welcome!'), style: K.display(30)),
              Text(app.bi('बस 4 बातें', 'Just 4 things'), style: K.small.copyWith(fontSize: 15)),
              const SizedBox(height: 18),
              TextField(
                controller: _name,
                textCapitalization: TextCapitalization.words,
                decoration: InputDecoration(labelText: app.bi('तुम्हारा नाम', 'Your name')),
              ),
              if (!teacher) ...[
                const SizedBox(height: 16),
                Text(app.bi('कक्षा', 'Class'), style: const TextStyle(fontWeight: FontWeight.w700)),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    for (final g in [8, 9, 10, 11, 12])
                      ChoiceChip(
                        label: Text('$g'),
                        selected: _grade == g,
                        onSelected: (_) => setState(() => _grade = g),
                        labelStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                      ),
                  ],
                ),
                const SizedBox(height: 16),
                KCard(
                  onTap: _pickDob,
                  child: Row(
                    children: [
                      const Icon(Icons.cake_rounded, color: K.peachInk),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(app.bi('जन्म तारीख', 'Date of birth'), style: const TextStyle(fontWeight: FontWeight.w600)),
                            Text(
                              _dob == null
                                  ? app.t('चुनें (पैसे के नियमों के लिए)', 'Pick one (decides how earnings are paid)')
                                  : formatDate(_dob),
                              style: K.small,
                            ),
                          ],
                        ),
                      ),
                      const Icon(Icons.chevron_right_rounded, color: K.muted),
                    ],
                  ),
                ),
              ],
              const SizedBox(height: 16),
              TextField(
                controller: _district,
                textCapitalization: TextCapitalization.words,
                decoration: InputDecoration(labelText: app.bi('ज़िला', 'District'), hintText: 'Pune'),
              ),
              const SizedBox(height: 20),
              Text(app.bi('सहमति', 'Consent'), style: const TextStyle(fontWeight: FontWeight.w700)),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                value: _appUse,
                onChanged: (v) => setState(() => _appUse = v ?? false),
                title: Text(app.t('मैं Kaabil इस्तेमाल करने के लिए सहमत हूँ', 'I agree to use Kaabil')),
                subtitle: Text(
                  app.t('जवाब तुम्हारे स्कूल और ज़िले में ही रहते हैं।', 'Answers stay with your school and district.'),
                  style: K.small,
                ),
              ),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                value: _voice,
                onChanged: (v) => setState(() => _voice = v ?? false),
                title: Text(app.t('मेरी आवाज़ रिकॉर्ड हो सकती है', 'My voice can be recorded')),
                subtitle: Text(
                  app.t('बोलकर जवाब देने के लिए। कभी भी बंद कर सकते हो।', 'To answer by speaking. You can turn it off any time.'),
                  style: K.small,
                ),
              ),
              if (!teacher && _minor)
                CheckboxListTile(
                  contentPadding: EdgeInsets.zero,
                  value: _guardian,
                  onChanged: (v) => setState(() => _guardian = v ?? false),
                  title: Text(app.t('मेरे माता-पिता / अभिभावक सहमत हैं', 'My parent or guardian agrees')),
                  subtitle: Text(app.t('18 से कम उम्र के लिए ज़रूरी', 'Needed for anyone under 18'), style: K.small),
                ),
              if (_error != null)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 8),
                  child: Text(_error!, style: const TextStyle(color: K.red)),
                ),
              const SizedBox(height: 12),
              BigButton(label: app.bi('शुरू करें', "Let's start"), busy: _busy, onPressed: _save),
            ],
          ),
        ),
      ),
    );
  }
}
