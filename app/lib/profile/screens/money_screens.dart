// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/theme.dart';
import '../app.dart';
import '../state.dart';
import '../ui.dart';
import 'career_screens.dart' show rupees;
import 'know_me_screen.dart';

/// Status words: only eligible / not eligible / not sure (never "you will get it"), always with an icon.
(String, Color, Color, IconData) statusLook(ProfileState app, SchemeStatus status) => switch (status) {
  SchemeStatus.eligible => (
    app.l('You look eligible', 'आप पात्र लगते हैं', 'तुम्ही पात्र दिसता'),
    K.greenTint,
    K.greenInk,
    Icons.check_circle_outline,
  ),
  SchemeStatus.notEligible => (app.l('Not eligible', 'पात्र नहीं', 'पात्र नाही'), K.greyTint, K.grey, Icons.block),
  SchemeStatus.notSure => (
    app.l('Not sure yet', 'अभी पक्का नहीं', 'अजून खात्री नाही'),
    K.amberTint,
    K.amberInk,
    Icons.help_outline,
  ),
};

(String, Color, IconData) verdictLook(ProfileState app, Verdict v) => switch (v) {
  Verdict.met => (app.l('Met', 'पूरा', 'पूर्ण'), K.green, Icons.check),
  Verdict.notMet => (app.l('Not met', 'पूरा नहीं', 'पूर्ण नाही'), K.red, Icons.close),
  Verdict.notSure => (app.l('Not known', 'पता नहीं', 'माहीत नाही'), K.amber, Icons.help_outline),
};

String _date(DateTime d) => '${d.day.toString().padLeft(2, '0')}-${d.month.toString().padLeft(2, '0')}-${d.year}';

class SchemeStatusChip extends StatelessWidget {
  const SchemeStatusChip({super.key, required this.status});

  final SchemeStatus status;

  @override
  Widget build(BuildContext context) {
    final (label, bg, ink, icon) = statusLook(context.profileState, status);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(14)),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 16, color: ink),
          const SizedBox(width: 4),
          Flexible(
            child: Text(
              label,
              style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: ink),
            ),
          ),
        ],
      ),
    );
  }
}

/// "My scholarships": every scheme checked, eligible first.
class MoneyResultsScreen extends StatefulWidget {
  const MoneyResultsScreen({super.key});

  @override
  State<MoneyResultsScreen> createState() => _MoneyResultsScreenState();
}

class _MoneyResultsScreenState extends State<MoneyResultsScreen> {
  bool _loading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (context.profileState.eligibility == null) _load();
    });
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      await context.profileState.refreshEligibility();
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final check = app.eligibility;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              padding: const EdgeInsets.only(bottom: 24),
              children: [
                const ScreenHeader(en: 'My scholarships', hi: 'मेरी छात्रवृत्तियाँ', mr: 'माझ्या शिष्यवृत्ती'),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      if (_loading) const Center(child: CircularProgressIndicator()),
                      if (_error != null) Text(_error!, style: const TextStyle(color: K.red)),
                      if (!_loading && check == null && _error == null)
                        Text(
                          app.l(
                            'No check yet. Tap "Check again" to start.',
                            'अभी कोई जाँच नहीं हुई। शुरू करने के लिए "फिर से जाँचें" दबाएँ।',
                            'अजून तपासणी झाली नाही. सुरू करण्यासाठी "पुन्हा तपासा" दाबा.',
                          ),
                          style: const TextStyle(color: K.muted),
                        ),
                      if (check != null) ...[
                        Text(
                          app.l(
                            'Checked against each scheme\'s official rules. Apply only on official .gov.in sites; '
                                'nobody should ask you for a fee.',
                            'हर योजना के सरकारी नियमों से जाँचा गया। आवेदन केवल सरकारी .gov.in साइट पर करें; '
                                'कोई आपसे फ़ीस न माँगे।',
                            'प्रत्येक योजनेच्या अधिकृत नियमांनुसार तपासले. अर्ज फक्त अधिकृत .gov.in साइटवर करा; '
                                'कोणीही तुमच्याकडे फी मागू नये.',
                          ),
                          style: const TextStyle(fontSize: 14, color: K.muted),
                        ),
                        const SizedBox(height: 12),
                        for (final r in check.results) ...[_SchemeCard(result: r), const SizedBox(height: 12)],
                      ],
                      const SizedBox(height: 8),
                      FilledButton.icon(
                        key: const Key('check-again'),
                        icon: const Icon(Icons.refresh),
                        label: Text(app.l('Check again', 'फिर से जाँचें', 'पुन्हा तपासा')),
                        onPressed: () => Navigator.of(context).pushReplacement(
                          MaterialPageRoute<void>(builder: (_) => const KnowMeScreen(workflow: 'eligibility')),
                        ),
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

class _SchemeCard extends StatelessWidget {
  const _SchemeCard({required this.result});

  final SchemeResultData result;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    // What stands in the way: rules not met first, then what is not known yet.
    final blocking = [
      ...result.criteria.where((c) => c.finalVerdict == Verdict.notMet),
      ...result.criteria.where((c) => c.finalVerdict == Verdict.notSure),
    ].take(2).toList();
    return Material(
      key: Key('scheme-${result.schemeId}'),
      color: K.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(20),
        side: const BorderSide(color: K.line),
      ),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () =>
            Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => SchemeDetailScreen(result: result))),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 14, 16, 14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(result.shortName, style: K.display(20, height: 1.15)),
              Text(result.schemeName, style: const TextStyle(fontSize: 12, color: K.muted)),
              const SizedBox(height: 8),
              SchemeStatusChip(status: result.status),
              const SizedBox(height: 8),
              Text(result.benefit, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
              if (blocking.isNotEmpty) ...[
                const SizedBox(height: 6),
                for (final c in blocking)
                  Text(
                    '• ${c.text}',
                    style: TextStyle(fontSize: 14, color: c.finalVerdict == Verdict.notMet ? K.red : K.amberInk),
                  ),
              ],
              if (result.needsTeacherCheck)
                Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Text(
                    app.l(
                      'Ask your teacher to check this one with you.',
                      'इसे अपने टीचर के साथ जाँचें।',
                      'हे तुमच्या शिक्षकांसोबत तपासा.',
                    ),
                    key: Key('teacher-check-${result.schemeId}'),
                    style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: K.amberInk),
                  ),
                ),
              const SizedBox(height: 6),
              _DeadlineLine(result: result),
              Align(
                alignment: Alignment.centerRight,
                child: Text(
                  app.l('Rules and documents ›', 'नियम और दस्तावेज़ ›', 'नियम आणि कागदपत्रे ›'),
                  style: const TextStyle(fontSize: 13, color: K.blue, fontWeight: FontWeight.w700),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _DeadlineLine extends StatelessWidget {
  const _DeadlineLine({required this.result});

  final SchemeResultData result;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    if (result.deadlinePassed) {
      return Text(
        '${app.l('Deadline passed.', 'आख़िरी तारीख़ निकल गई।', 'शेवटची तारीख गेली.')} ${result.nextRoundNote ?? ''}',
        style: const TextStyle(fontSize: 13, color: K.red),
      );
    }
    final closes = result.closesOn;
    if (closes == null) {
      return Text(result.nextRoundNote ?? '', style: const TextStyle(fontSize: 13, color: K.muted));
    }
    return Text(
      '${app.l('Apply by', 'आख़िरी तारीख़', 'शेवटची तारीख')}: ${_date(closes)}',
      style: const TextStyle(fontSize: 13, color: K.muted),
    );
  }
}

/// One scheme in full: every rule with its verdict and the official clause it comes from, what it pays,
/// documents and the official apply link.
class SchemeDetailScreen extends StatelessWidget {
  const SchemeDetailScreen({super.key, required this.result});

  final SchemeResultData result;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              padding: const EdgeInsets.only(bottom: 24),
              children: [
                ScreenHeader(en: result.shortName, hi: result.shortName, mr: result.shortName),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(result.schemeName, style: const TextStyle(fontSize: 13, color: K.muted)),
                      const SizedBox(height: 8),
                      Align(
                        alignment: Alignment.centerLeft,
                        child: SchemeStatusChip(status: result.status),
                      ),
                      const SizedBox(height: 10),
                      Text(result.benefit, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
                      for (final a in result.amounts)
                        Text(
                          '${a.label}: ${rupees(a.rupees)}${a.period == 'year' ? app.l(' a year', ' सालाना', ' दरवर्षी') : ''}',
                          style: const TextStyle(fontSize: 14),
                        ),
                      const SizedBox(height: 4),
                      _DeadlineLine(result: result),
                      _heading(app.l('The rules, one by one', 'नियम, एक-एक करके', 'नियम, एकेक करून')),
                      for (final c in result.criteria) ...[_CriterionBox(criterion: c), const SizedBox(height: 8)],
                      if (result.documents.isNotEmpty) ...[
                        _heading(app.l('Documents you need', 'ज़रूरी दस्तावेज़', 'लागणारी कागदपत्रे')),
                        for (final d in result.documents)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 4),
                            child: Row(
                              children: [
                                const Icon(Icons.description_outlined, size: 18, color: K.muted),
                                const SizedBox(width: 8),
                                Expanded(child: Text(d.name, style: const TextStyle(fontSize: 15))),
                              ],
                            ),
                          ),
                      ],
                      _heading(
                        app.l(
                          'Apply here (official site)',
                          'यहाँ आवेदन करें (सरकारी साइट)',
                          'इथे अर्ज करा (अधिकृत साइट)',
                        ),
                      ),
                      SelectableText(
                        result.applyUrl,
                        key: const Key('apply-url'),
                        style: const TextStyle(fontSize: 15, color: K.blue),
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

  Widget _heading(String text) => Padding(
    padding: const EdgeInsets.only(top: 18, bottom: 8),
    child: Text(text, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
  );
}

class _CriterionBox extends StatelessWidget {
  const _CriterionBox({required this.criterion});

  final CriterionData criterion;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final (label, ink, icon) = verdictLook(app, criterion.finalVerdict);
    return Container(
      key: Key('criterion-${criterion.id}'),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: K.surface,
        border: Border.all(color: K.line),
        borderRadius: BorderRadius.circular(14),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(icon, size: 20, color: ink),
              const SizedBox(width: 8),
              Expanded(
                child: Text(criterion.text, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
              ),
              Text(
                label,
                style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: ink),
              ),
            ],
          ),
          if (criterion.reason.isNotEmpty && criterion.reason != criterion.text)
            Padding(
              padding: const EdgeInsets.only(top: 4, left: 28),
              child: Text(criterion.reason, style: const TextStyle(fontSize: 14, color: K.muted)),
            ),
          Padding(
            padding: const EdgeInsets.only(top: 6, left: 28),
            child: Text(
              '${app.l('Official rule', 'सरकारी नियम', 'अधिकृत नियम')} ${criterion.clause.clauseId}: '
              '"${criterion.clause.text}"',
              key: Key('clause-${criterion.id}'),
              style: const TextStyle(fontSize: 13, fontStyle: FontStyle.italic, color: K.grey),
            ),
          ),
        ],
      ),
    );
  }
}
