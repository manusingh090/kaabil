// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/theme.dart';
import '../app.dart';
import '../state.dart';
import '../ui.dart';
import 'career_screens.dart' show rupees;
import 'form_screens.dart';
import 'know_me_screen.dart';

// Find money screens, following the team's "Kaabil UI Concepts" design: counts at the top, a short card per
// scheme with a coloured top edge, the rule checklist behind "Why?", the schemes that are not open folded
// into one row, and every official word one tap away.

/// Status words: only eligible / not eligible / not sure (never "you will get it"), always with an icon.
(String, Color, Color, IconData) statusLook(ProfileState app, SchemeStatus status) => switch (status) {
  SchemeStatus.eligible => (
    app.l('You look eligible', 'आप पात्र लगते हैं', 'तुम्ही पात्र दिसता'),
    K.greenTint,
    K.green,
    Icons.check_circle_outline,
  ),
  SchemeStatus.notEligible => (
    app.l('Not eligible', 'पात्र नहीं', 'पात्र नाही'),
    K.greyTint,
    K.grey,
    Icons.cancel_outlined,
  ),
  SchemeStatus.notSure => (
    app.l('Not sure yet', 'अभी पक्का नहीं', 'अजून खात्री नाही'),
    K.amberTint,
    K.amber,
    Icons.help_outline,
  ),
};

(String, Color, IconData) verdictLook(ProfileState app, Verdict v) => switch (v) {
  Verdict.met => (app.l('Met', 'पूरा', 'पूर्ण'), K.green, Icons.check_circle),
  Verdict.notMet => (app.l('Not met', 'पूरा नहीं', 'पूर्ण नाही'), K.red, Icons.cancel),
  Verdict.notSure => (app.l('Not known', 'पता नहीं', 'माहीत नाही'), K.amber, Icons.help),
};

String _date(DateTime d) => '${d.day.toString().padLeft(2, '0')}-${d.month.toString().padLeft(2, '0')}-${d.year}';

/// What stands in the way first: rules not met, then not known, then met.
List<CriterionData> _ordered(List<CriterionData> criteria) => [
  ...criteria.where((c) => c.finalVerdict == Verdict.notMet),
  ...criteria.where((c) => c.finalVerdict == Verdict.notSure),
  ...criteria.where((c) => c.finalVerdict == Verdict.met),
];

/// "₹12,000/year" from the first amount, or null.
String? _amount(ProfileState app, SchemeResultData r) {
  if (r.amounts.isEmpty) return null;
  final a = r.amounts.first;
  final per = switch (a.period) {
    'year' => app.l('/year', '/साल', '/वर्ष'),
    'month' => app.l('/month', '/महीना', '/महिना'),
    _ => '',
  };
  return '${rupees(a.rupees)}$per';
}

/// The official link, to copy and open on the official site. Never a fee.
Future<void> showApply(BuildContext context, SchemeResultData r) {
  final app = context.profileState;
  return showModalBottomSheet<void>(
    context: context,
    showDragHandle: true,
    builder: (sheet) => SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              app.l('Apply on the official site', 'सरकारी साइट पर आवेदन करें', 'अधिकृत साइटवर अर्ज करा'),
              style: K.display(20),
            ),
            const SizedBox(height: 4),
            Text(r.schemeName, style: K.small),
            const SizedBox(height: 12),
            SelectableText(
              r.applyUrl,
              key: const Key('apply-sheet-url'),
              style: const TextStyle(fontSize: 16, color: K.blue, fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 12),
            FilledButton.icon(
              key: const Key('copy-apply-url'),
              icon: const Icon(Icons.copy),
              label: Text(app.l('Copy link', 'लिंक कॉपी करें', 'लिंक कॉपी करा')),
              onPressed: () async {
                await Clipboard.setData(ClipboardData(text: r.applyUrl));
                if (sheet.mounted) Navigator.of(sheet).pop();
                if (context.mounted) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(
                      content: Text(
                        app.l(
                          'Link copied. Open it in your browser.',
                          'लिंक कॉपी हो गया। इसे ब्राउज़र में खोलें।',
                          'लिंक कॉपी झाली. ती ब्राउझरमध्ये उघडा.',
                        ),
                      ),
                    ),
                  );
                }
              },
            ),
            const SizedBox(height: 10),
            Text(
              app.l(
                'Apply only on this official site. Nobody should ask you for a fee.',
                'केवल इसी सरकारी साइट पर आवेदन करें। कोई आपसे फ़ीस न माँगे।',
                'फक्त याच अधिकृत साइटवर अर्ज करा. कोणीही तुमच्याकडे फी मागू नये.',
              ),
              style: K.small,
            ),
          ],
        ),
      ),
    ),
  );
}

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

/// White card with a coloured top edge, as in the design.
class _EdgeCard extends StatelessWidget {
  const _EdgeCard({super.key, required this.edge, required this.child, this.onTap});

  final Color edge;
  final Widget child;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) => Material(
    color: K.surface,
    shape: RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(18),
      side: const BorderSide(color: K.line),
    ),
    clipBehavior: Clip.antiAlias,
    child: InkWell(
      onTap: onTap,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Container(height: 4, color: edge),
          Padding(padding: const EdgeInsets.fromLTRB(14, 10, 14, 12), child: child),
        ],
      ),
    ),
  );
}

/// One rule as a checklist line: icon, the rule in plain words.
class _CheckLine extends StatelessWidget {
  const _CheckLine({required this.criterion});

  final CriterionData criterion;

  @override
  Widget build(BuildContext context) {
    final (label, ink, icon) = verdictLook(context.profileState, criterion.finalVerdict);
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 20, color: ink, semanticLabel: label),
          const SizedBox(width: 8),
          Expanded(child: Text(criterion.text, style: const TextStyle(fontSize: 14, height: 1.3))),
        ],
      ),
    );
  }
}

/// "Find money" results: every scheme checked, eligible first.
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

  void _checkAgain() => Navigator.of(
    context,
  ).pushReplacement(MaterialPageRoute<void>(builder: (_) => const KnowMeScreen(workflow: 'eligibility')));

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final check = app.eligibility;
    final results = check?.results ?? const <SchemeResultData>[];
    final yes = results.where((r) => r.status == SchemeStatus.eligible).toList();
    final maybe = results.where((r) => r.status == SchemeStatus.notSure).toList();
    final no = results.where((r) => r.status == SchemeStatus.notEligible).toList();
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              padding: const EdgeInsets.only(bottom: 24),
              children: [
                ScreenHeader(
                  en: 'Find money',
                  hi: 'पैसा ढूँढो',
                  mr: 'पैसे शोधा',
                  below: Text(
                    app.l(
                      'Scholarships and schemes you can claim',
                      'छात्रवृत्ति और योजनाएँ जो आप पा सकते हैं',
                      'शिष्यवृत्ती आणि योजना ज्यांचा तुम्ही दावा करू शकता',
                    ),
                    style: K.small,
                  ),
                ),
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
                          style: K.small,
                        ),
                      if (check != null) ...[
                        Row(
                          children: [
                            _Count(
                              key: const Key('count-eligible'),
                              n: yes.length,
                              label: app.l('Eligible', 'पात्र', 'पात्र'),
                              bg: K.greenTint,
                              ink: K.green,
                            ),
                            const SizedBox(width: 8),
                            _Count(
                              key: const Key('count-maybe'),
                              n: maybe.length,
                              label: app.l('Maybe', 'शायद', 'कदाचित'),
                              bg: K.amberTint,
                              ink: K.amber,
                            ),
                            const SizedBox(width: 8),
                            _Count(
                              key: const Key('count-no'),
                              n: no.length,
                              label: app.l('Not now', 'अभी नहीं', 'आत्ता नाही'),
                              bg: K.greyTint,
                              ink: K.grey,
                            ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        for (final r in [...yes, ...maybe]) ...[_SchemeCard(result: r), const SizedBox(height: 12)],
                        if (no.isNotEmpty) _NotNow(results: no),
                        const SizedBox(height: 14),
                        Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Icon(Icons.shield_outlined, size: 16, color: K.muted),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                app.l(
                                  'Rules decide, AI explains. Every result is linked to an official source. '
                                      'Apply only on official .gov.in sites; nobody should ask you for a fee.',
                                  'नियम तय करते हैं, AI सिर्फ़ समझाता है। हर नतीजा सरकारी स्रोत से जुड़ा है। '
                                      'आवेदन केवल सरकारी .gov.in साइट पर करें; कोई आपसे फ़ीस न माँगे।',
                                  'नियम ठरवतात, AI फक्त समजावते. प्रत्येक निकाल अधिकृत स्रोताशी जोडलेला आहे. '
                                      'अर्ज फक्त अधिकृत .gov.in साइटवर करा; कोणीही तुमच्याकडे फी मागू नये.',
                                ),
                                style: K.tiny,
                              ),
                            ),
                          ],
                        ),
                      ],
                      const SizedBox(height: 16),
                      const FillFormCard(),
                      const SizedBox(height: 12),
                      OutlinedButton.icon(
                        key: const Key('check-again'),
                        icon: const Icon(Icons.refresh),
                        style: OutlinedButton.styleFrom(minimumSize: const Size(44, 48)),
                        label: Text(app.l('Check again', 'फिर से जाँचें', 'पुन्हा तपासा')),
                        onPressed: _checkAgain,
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

class _Count extends StatelessWidget {
  const _Count({super.key, required this.n, required this.label, required this.bg, required this.ink});

  final int n;
  final String label;
  final Color bg;
  final Color ink;

  @override
  Widget build(BuildContext context) => Expanded(
    child: Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(14)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '$n',
            style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700, color: ink),
          ),
          Text(label, style: TextStyle(fontSize: 12, color: ink)),
        ],
      ),
    ),
  );
}

/// An eligible or not-sure scheme: status, amount, name, documents, Apply / Answer, and "Why?" for the
/// rule checklist. Tapping the card opens every rule with its official words.
class _SchemeCard extends StatefulWidget {
  const _SchemeCard({required this.result});

  final SchemeResultData result;

  @override
  State<_SchemeCard> createState() => _SchemeCardState();
}

class _SchemeCardState extends State<_SchemeCard> {
  bool _why = false;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final r = widget.result;
    final (label, _, ink, icon) = statusLook(app, r.status);
    final eligible = r.status == SchemeStatus.eligible;
    final unknownRules = r.criteria.where((c) => c.finalVerdict == Verdict.notSure).toList();
    final unknown = unknownRules.length;
    final amount = _amount(app, r);
    return _EdgeCard(
      key: Key('scheme-${r.schemeId}'),
      edge: eligible ? K.green : const Color(0xFFD99A1E),
      onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => SchemeDetailScreen(result: r))),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, size: 22, color: ink),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  eligible || unknown == 0
                      ? label
                      : '$label · ${app.l('$unknown not known', '$unknown पता नहीं', '$unknown माहीत नाही')}',
                  style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: ink),
                ),
              ),
              if (amount != null) Text(amount, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
            ],
          ),
          const SizedBox(height: 6),
          Text(r.shortName, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
          if (!eligible && unknownRules.isNotEmpty)
            Container(
              key: Key('unknown-${r.schemeId}'),
              width: double.infinity,
              margin: const EdgeInsets.only(top: 6),
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              decoration: BoxDecoration(color: K.amberTint, borderRadius: BorderRadius.circular(12)),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    app.l('Not known yet', 'अभी पता नहीं', 'अजून माहीत नाही'),
                    style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: K.amberInk),
                  ),
                  for (final c in unknownRules.take(2)) Text(c.text, style: const TextStyle(fontSize: 14)),
                ],
              ),
            ),
          if (r.documents.isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(
              '${app.l('Documents', 'कागज़', 'कागदपत्रे')}: ${r.documents.take(2).map((d) => d.name).join(', ')}'
              '${r.documents.length > 2 ? app.l(' +${r.documents.length - 2} more', ' +${r.documents.length - 2} और', ' +${r.documents.length - 2} आणखी') : ''}',
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: K.small,
            ),
          ],
          _DeadlineLine(result: r),
          if (r.needsTeacherCheck)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(
                app.l(
                  'Ask your mentor to check this one with you.',
                  'इसे अपने मेंटर के साथ जाँचें।',
                  'हे तुमच्या मार्गदर्शकांसोबत तपासा.',
                ),
                key: Key('teacher-check-${r.schemeId}'),
                style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: K.amberInk),
              ),
            ),
          if (_why) ...[
            const SizedBox(height: 10),
            for (final c in _ordered(r.criteria)) _CheckLine(criterion: c),
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton(
                key: Key('rules-${r.schemeId}'),
                onPressed: () =>
                    Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => SchemeDetailScreen(result: r))),
                child: Text(
                  app.l('Official words and details ›', 'सरकारी शब्द और पूरी जानकारी ›', 'अधिकृत शब्द आणि माहिती ›'),
                ),
              ),
            ),
          ],
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: FilledButton(
                  key: Key('apply-${r.schemeId}'),
                  style: FilledButton.styleFrom(
                    backgroundColor: eligible ? K.green : K.blue,
                    minimumSize: const Size(44, 44),
                  ),
                  onPressed: () => showApply(context, r),
                  child: Text(
                    eligible
                        ? app.l('Apply', 'आवेदन करें', 'अर्ज करा')
                        : app.l('Official site', 'सरकारी साइट', 'अधिकृत साइट'),
                    textAlign: TextAlign.center,
                  ),
                ),
              ),
              const SizedBox(width: 8),
              OutlinedButton.icon(
                key: Key('why-${r.schemeId}'),
                style: OutlinedButton.styleFrom(minimumSize: const Size(44, 44)),
                icon: Icon(_why ? Icons.expand_less : Icons.expand_more, size: 18),
                label: Text(app.l('Why?', 'क्यों?', 'का?')),
                onPressed: () => setState(() => _why = !_why),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

/// The schemes that are not open now, folded into one grey row; open it to see the rule that stops each.
class _NotNow extends StatefulWidget {
  const _NotNow({required this.results});

  final List<SchemeResultData> results;

  @override
  State<_NotNow> createState() => _NotNowState();
}

class _NotNowState extends State<_NotNow> {
  bool _open = false;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final n = widget.results.length;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Material(
          color: K.greyTint,
          borderRadius: BorderRadius.circular(16),
          clipBehavior: Clip.antiAlias,
          child: InkWell(
            key: const Key('not-now'),
            onTap: () => setState(() => _open = !_open),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
              child: Row(
                children: [
                  const Icon(Icons.cancel_outlined, size: 20, color: K.grey),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      app.l(
                        n == 1 ? '1 scheme not now · see why' : '$n schemes not now · see why',
                        '$n योजनाएँ अभी नहीं · क्यों देखें',
                        '$n योजना आत्ता नाहीत · का ते पहा',
                      ),
                      style: const TextStyle(fontSize: 14),
                    ),
                  ),
                  Icon(_open ? Icons.expand_less : Icons.chevron_right, color: K.grey),
                ],
              ),
            ),
          ),
        ),
        if (_open)
          for (final r in widget.results) ...[
            const SizedBox(height: 8),
            _EdgeCard(
              key: Key('scheme-${r.schemeId}'),
              edge: const Color(0xFF8A8F9C),
              onTap: () =>
                  Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => SchemeDetailScreen(result: r))),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(r.shortName, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
                      ),
                      const SchemeStatusChip(status: SchemeStatus.notEligible),
                    ],
                  ),
                  const SizedBox(height: 6),
                  for (final c in r.criteria.where((c) => c.finalVerdict == Verdict.notMet)) _CheckLine(criterion: c),
                  Text(
                    app.l('Details ›', 'पूरी जानकारी ›', 'माहिती ›'),
                    style: const TextStyle(fontSize: 13, color: K.blue),
                  ),
                ],
              ),
            ),
          ],
      ],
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
    if (closes == null) return const SizedBox.shrink();
    return Text('${app.l('Apply by', 'आख़िरी तारीख़', 'शेवटची तारीख')}: ${_date(closes)}', style: K.small);
  }
}

/// One scheme in full: the rule checklist (each rule opens to its reason and official words), what it pays,
/// documents and the official apply link.
class SchemeDetailScreen extends StatelessWidget {
  const SchemeDetailScreen({super.key, required this.result});

  final SchemeResultData result;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final r = result;
    final (_, _, ink, _) = statusLook(app, r.status);
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              padding: const EdgeInsets.only(bottom: 24),
              children: [
                ScreenHeader(
                  en: r.shortName,
                  hi: r.shortName,
                  mr: r.shortName,
                  below: Text(r.schemeName, style: K.small),
                ),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      _EdgeCard(
                        edge: ink,
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            SchemeStatusChip(status: r.status),
                            const SizedBox(height: 8),
                            Text(r.benefit, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
                            for (final a in r.amounts)
                              Text(
                                '${a.label}: ${rupees(a.rupees)}${a.period == 'year' ? app.l(' a year', ' सालाना', ' दरवर्षी') : ''}',
                                style: const TextStyle(fontSize: 14),
                              ),
                            const SizedBox(height: 4),
                            _DeadlineLine(result: r),
                          ],
                        ),
                      ),
                      _heading(
                        app.l(
                          'The rules · tap one for the official words',
                          'नियम · सरकारी शब्दों के लिए दबाएँ',
                          'नियम · अधिकृत शब्दांसाठी दाबा',
                        ),
                      ),
                      Container(
                        decoration: BoxDecoration(
                          color: K.surface,
                          border: Border.all(color: K.line),
                          borderRadius: BorderRadius.circular(16),
                        ),
                        child: Column(
                          children: [
                            for (final (i, c) in _ordered(r.criteria).indexed) ...[
                              if (i > 0) const Divider(height: 1, color: K.line),
                              _CriterionRow(criterion: c),
                            ],
                          ],
                        ),
                      ),
                      if (r.documents.isNotEmpty) ...[
                        _heading(app.l('Documents you need', 'ज़रूरी दस्तावेज़', 'लागणारी कागदपत्रे')),
                        for (final d in r.documents)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 6),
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
                        r.applyUrl,
                        key: const Key('apply-url'),
                        style: const TextStyle(fontSize: 15, color: K.blue),
                      ),
                      const SizedBox(height: 10),
                      FilledButton.icon(
                        key: const Key('apply'),
                        icon: const Icon(Icons.open_in_new),
                        style: FilledButton.styleFrom(
                          backgroundColor: r.status == SchemeStatus.eligible ? K.green : K.blue,
                          minimumSize: const Size(44, 48),
                        ),
                        label: Text(app.l('Apply', 'आवेदन करें', 'अर्ज करा')),
                        onPressed: () => showApply(context, r),
                      ),
                      const SizedBox(height: 8),
                      OutlinedButton.icon(
                        key: const Key('fill-scheme-form'),
                        icon: const Icon(Icons.edit_document),
                        style: OutlinedButton.styleFrom(minimumSize: const Size(44, 48)),
                        label: Text(
                          app.l(
                            "Fill this scheme's form for me",
                            'इस योजना का फ़ॉर्म मेरे लिए भरो',
                            'या योजनेचा फॉर्म माझ्यासाठी भरा',
                          ),
                        ),
                        onPressed: () => Navigator.of(
                          context,
                        ).push(MaterialPageRoute<void>(builder: (_) => const FormsScreen())),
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

/// One rule: icon, plain words and verdict; tap to see why and the official clause.
class _CriterionRow extends StatefulWidget {
  const _CriterionRow({required this.criterion});

  final CriterionData criterion;

  @override
  State<_CriterionRow> createState() => _CriterionRowState();
}

class _CriterionRowState extends State<_CriterionRow> {
  bool _open = false;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final c = widget.criterion;
    final (label, ink, icon) = verdictLook(app, c.finalVerdict);
    return InkWell(
      key: Key('criterion-${c.id}'),
      onTap: () => setState(() => _open = !_open),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(12, 10, 8, 10),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Icon(icon, size: 20, color: ink),
                const SizedBox(width: 8),
                Expanded(child: Text(c.text, style: const TextStyle(fontSize: 15, height: 1.3))),
                const SizedBox(width: 6),
                Text(
                  label,
                  style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: ink),
                ),
                Icon(_open ? Icons.expand_less : Icons.expand_more, size: 20, color: K.muted),
              ],
            ),
            if (_open) ...[
              if (c.reason.isNotEmpty && c.reason != c.text)
                Padding(
                  padding: const EdgeInsets.only(top: 6, left: 28),
                  child: Text(c.reason, style: const TextStyle(fontSize: 14, color: K.muted)),
                ),
              Container(
                margin: const EdgeInsets.only(top: 8, left: 28),
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(color: K.bg, borderRadius: BorderRadius.circular(10)),
                child: Text(
                  '${app.l('Official rule', 'सरकारी नियम', 'अधिकृत नियम')} ${c.clause.clauseId}: "${c.clause.text}"',
                  key: Key('clause-${c.id}'),
                  style: const TextStyle(fontSize: 13, fontStyle: FontStyle.italic, color: K.grey),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// Fill any form, inside Find money: the student uploads a scholarship's fillable PDF and gets it back
/// filled from their profile and answers (the form flow in form_screens.dart).
class FillFormCard extends StatelessWidget {
  const FillFormCard({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Material(
      key: const Key('fill-form'),
      color: K.blueTint,
      borderRadius: BorderRadius.circular(20),
      child: InkWell(
        borderRadius: BorderRadius.circular(20),
        onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const FormsScreen())),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Row(
            children: [
              const Icon(Icons.edit_document, color: K.blue, size: 30),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      app.l('Fill a scholarship form', 'छात्रवृत्ति फ़ॉर्म भरो', 'शिष्यवृत्ती फॉर्म भरा'),
                      style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      app.l(
                        'Upload the form (PDF). We fill it from your profile and give it back.',
                        'फ़ॉर्म (PDF) डालें। हम आपकी प्रोफ़ाइल से भरकर वापस देंगे।',
                        'फॉर्म (PDF) टाका. आम्ही तुमच्या प्रोफाइलमधून भरून परत देऊ.',
                      ),
                      style: K.small,
                    ),
                  ],
                ),
              ),
              const Icon(Icons.chevron_right, color: K.blue),
            ],
          ),
        ),
      ),
    );
  }
}
