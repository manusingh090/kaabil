// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/theme.dart';
import '../app.dart';
import '../state.dart';
import '../ui.dart';
import 'know_me_screen.dart';

/// "₹2,000" with Indian digit grouping (12,34,567).
String rupees(int value) {
  final digits = '$value';
  if (digits.length <= 3) return '₹$digits';
  final last3 = digits.substring(digits.length - 3);
  var rest = digits.substring(0, digits.length - 3);
  final groups = <String>[];
  while (rest.length > 2) {
    groups.insert(0, rest.substring(rest.length - 2));
    rest = rest.substring(0, rest.length - 2);
  }
  if (rest.isNotEmpty) groups.insert(0, rest);
  return '₹${groups.join(',')},$last3';
}

String costRange(int min, int max) => min == max ? rupees(min) : '${rupees(min)} – ${rupees(max)}';

String statusLabel(ProfileState app, RouteStatus status) => switch (status) {
  RouteStatus.now => app.l('You can start now', 'अभी शुरू कर सकते हैं', 'आत्ता सुरू करू शकता'),
  RouteStatus.afterCurrent => app.l(
    'After your current class or course',
    'अभी की पढ़ाई के बाद',
    'सध्याच्या शिक्षणानंतर',
  ),
  RouteStatus.withStep => app.l('After one step first', 'पहले एक कदम के बाद', 'आधी एक पाऊल उचलल्यावर'),
  RouteStatus.blocked => app.l('Not open to you now', 'अभी आपके लिए नहीं', 'सध्या तुमच्यासाठी नाही'),
};

(Color, Color, IconData) statusColors(RouteStatus status) => switch (status) {
  RouteStatus.now => (K.greenTint, K.greenInk, Icons.check_circle_outline),
  RouteStatus.afterCurrent => (K.blueTint, K.blue, Icons.schedule),
  RouteStatus.withStep => (K.amberTint, K.amberInk, Icons.turn_right),
  RouteStatus.blocked => (K.greyTint, K.grey, Icons.block),
};

String whereLabel(ProfileState app, String where) => switch (where) {
  'local' => app.l('Near home', 'घर के पास', 'घराजवळ'),
  'district' => app.l('In your district', 'आपके ज़िले में', 'तुमच्या जिल्ह्यात'),
  'city' => app.l('In a city', 'शहर में', 'शहरात'),
  'online' => app.l('Online', 'ऑनलाइन', 'ऑनलाइन'),
  'distance' => app.l('Distance learning', 'दूरस्थ शिक्षा', 'दूरस्थ शिक्षण'),
  _ => where,
};

String fitLabel(ProfileState app, String fit) => switch (fit) {
  'strong' => app.l('Strong fit', 'बहुत मेल खाता है', 'खूप जुळते'),
  'good' => app.l('Good fit', 'अच्छा मेल', 'चांगले जुळते'),
  _ => app.l('Worth a look', 'देखने लायक', 'पाहण्यासारखे'),
};

/// Status is always an icon plus words, never colour alone.
class StatusChip extends StatelessWidget {
  const StatusChip({super.key, required this.status});

  final RouteStatus status;

  @override
  Widget build(BuildContext context) {
    final (bg, ink, icon) = statusColors(status);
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
              statusLabel(context.profileState, status),
              style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: ink),
            ),
          ),
        ],
      ),
    );
  }
}

/// "Official" or "estimate" next to pay, so the student knows how sure it is.
class PayBasis extends StatelessWidget {
  const PayBasis({super.key, required this.basis});

  final String basis;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final official = basis == 'official';
    return Text(
      official ? app.l('official', 'सरकारी आँकड़ा', 'अधिकृत') : app.l('estimate', 'अनुमान', 'अंदाज'),
      style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: official ? K.green : K.amber),
    );
  }
}

Widget _label(String text) => Padding(
  padding: const EdgeInsets.only(top: 12, bottom: 4),
  child: Text(
    text,
    style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: K.muted),
  ),
);

Widget _bullets(List<String> items) => Column(
  crossAxisAlignment: CrossAxisAlignment.start,
  children: [
    for (final item in items)
      Padding(
        padding: const EdgeInsets.only(bottom: 4),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Padding(
              padding: EdgeInsets.only(top: 7, right: 8),
              child: Icon(Icons.circle, size: 6, color: K.muted),
            ),
            Expanded(child: Text(item, style: const TextStyle(fontSize: 15, height: 1.35))),
          ],
        ),
      ),
  ],
);

/// "My paths": the latest plan, one card per path, and what the rules ruled out.
class CareerResultsScreen extends StatefulWidget {
  const CareerResultsScreen({super.key});

  @override
  State<CareerResultsScreen> createState() => _CareerResultsScreenState();
}

class _CareerResultsScreenState extends State<CareerResultsScreen> {
  bool _loading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (context.profileState.careerPlan == null) _load();
    });
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      await context.profileState.refreshCareerPlan();
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _newPlan() => Navigator.of(
    context,
  ).pushReplacement(MaterialPageRoute<void>(builder: (_) => const KnowMeScreen(workflow: 'career')));

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final plan = app.careerPlan;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              padding: const EdgeInsets.only(bottom: 24),
              children: [
                const ScreenHeader(en: 'My paths', hi: 'मेरे रास्ते', mr: 'माझे मार्ग'),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      if (_loading) const Center(child: CircularProgressIndicator()),
                      if (_error != null) Text(_error!, style: const TextStyle(color: K.red)),
                      if (!_loading && plan == null && _error == null)
                        Text(
                          app.l(
                            'No plan yet. Tap "New plan" to start.',
                            'अभी कोई प्लान नहीं है। शुरू करने के लिए "नया प्लान" दबाएँ।',
                            'अजून प्लॅन नाही. सुरू करण्यासाठी "नवीन प्लॅन" दाबा.',
                          ),
                          style: const TextStyle(color: K.muted),
                        ),
                      if (plan != null) ...[
                        Text(
                          app.l(
                            'Paths that fit you. Every cost and route is from a checked list.',
                            'आपके लिए रास्ते। हर खर्च और रास्ता जाँची गई सूची से है।',
                            'तुमच्यासाठी मार्ग. प्रत्येक खर्च आणि मार्ग तपासलेल्या यादीतून आहे.',
                          ),
                          style: const TextStyle(fontSize: 14, color: K.muted),
                        ),
                        const SizedBox(height: 12),
                        for (final card in plan.cards) ...[CareerCardView(card: card), const SizedBox(height: 14)],
                        if (plan.cards.isEmpty)
                          Text(
                            app.l(
                              'You set aside every path. Tap "New plan" for more.',
                              'आपने सब रास्ते हटा दिए। और रास्तों के लिए "नया प्लान" दबाएँ।',
                              'तुम्ही सर्व मार्ग काढले. आणखी मार्गांसाठी "नवीन प्लॅन" दाबा.',
                            ),
                            style: const TextStyle(color: K.muted),
                          ),
                        if (plan.ruledOut.isNotEmpty) _RuledOut(items: plan.ruledOut),
                      ],
                      const SizedBox(height: 16),
                      FilledButton.icon(
                        key: const Key('new-plan'),
                        icon: const Icon(Icons.refresh),
                        label: Text(app.l('New plan', 'नया प्लान', 'नवीन प्लॅन')),
                        onPressed: _newPlan,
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

class _RuledOut extends StatelessWidget {
  const _RuledOut({required this.items});

  final List<RuledOutData> items;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Theme(
      data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
      child: ExpansionTile(
        key: const Key('ruled-out'),
        tilePadding: EdgeInsets.zero,
        title: Text(
          app.l('Not open to you now, and why', 'अभी आपके लिए नहीं, और क्यों', 'सध्या तुमच्यासाठी नाही, आणि का'),
          style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
        ),
        children: [
          for (final r in items)
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.block, color: K.grey),
              title: Text(r.title),
              subtitle: Text(r.reason),
            ),
        ],
      ),
    );
  }
}

/// One suggested path.
class CareerCardView extends StatelessWidget {
  const CareerCardView({super.key, required this.card});

  final CareerCardData card;

  void _open(BuildContext context) => Navigator.of(context).push(
    MaterialPageRoute<void>(
      builder: (_) => CareerPathScreen(careerId: card.careerId, title: card.title),
    ),
  );

  Future<void> _feedback(BuildContext context, {required bool interested}) async {
    final app = context.profileState;
    final messenger = ScaffoldMessenger.of(context);
    try {
      await app.careerFeedback(card.careerId, interested: interested);
      messenger.showSnackBar(
        SnackBar(
          content: Text(
            interested
                ? app.l('Saved as interested', 'पसंद के रूप में सेव किया', 'आवडीचे म्हणून सेव्ह केले')
                : app.l(
                    'Removed. It stays out of your next plan.',
                    'हटा दिया। अगले प्लान में यह नहीं आएगा।',
                    'काढले. पुढच्या प्लॅनमध्ये हे येणार नाही.',
                  ),
          ),
        ),
      );
    } on ApiException catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final interested = app.interestedCareers.contains(card.careerId);
    final route = card.route;
    return Material(
      key: Key('career-${card.careerId}'),
      color: K.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(20),
        side: const BorderSide(color: K.line),
      ),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => _open(context),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 14, 16, 8),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(card.title, style: K.display(21, height: 1.15)),
                        Text(card.sector, style: const TextStyle(fontSize: 13, color: K.muted)),
                      ],
                    ),
                  ),
                  Tag(fitLabel(app, card.fit), blue: card.fit != 'possible'),
                ],
              ),
              if (card.addedBy == 'you_named_it')
                Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: Tag(app.l('You named this', 'आपने यह बताया था', 'तुम्ही हे सांगितले होते')),
                ),
              if (card.headline != null) ...[
                const SizedBox(height: 8),
                Text(card.headline!, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
              ],
              if (card.why.isNotEmpty) ...[
                _label(app.l('Why it fits you', 'यह आपके लिए क्यों', 'हे तुमच्यासाठी का')),
                _bullets([for (final w in card.why) w.point]),
              ],
              _label(app.l('How to get there', 'वहाँ कैसे पहुँचें', 'तिथे कसे पोहोचाल')),
              Text(route.label, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
              const SizedBox(height: 6),
              Wrap(
                spacing: 8,
                runSpacing: 6,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  StatusChip(status: route.status),
                  Text(
                    '${whereLabel(app, route.where)} · ${route.duration}',
                    style: const TextStyle(fontSize: 13, color: K.muted),
                  ),
                ],
              ),
              const SizedBox(height: 6),
              Text(
                '${app.l('Cost', 'खर्च', 'खर्च')}: ${costRange(route.costMin, route.costMax)}',
                key: Key('cost-${card.careerId}'),
                style: const TextStyle(fontSize: 14),
              ),
              Row(
                children: [
                  Flexible(
                    child: Text(
                      '${app.l('Starting pay', 'शुरुआती कमाई', 'सुरुवातीचा पगार')}: ${card.payStart} ',
                      style: const TextStyle(fontSize: 14),
                    ),
                  ),
                  PayBasis(basis: card.payBasis),
                ],
              ),
              if (card.firstSteps.isNotEmpty) ...[
                _label(app.l('First steps', 'पहले कदम', 'पहिली पावले')),
                _bullets(card.firstSteps),
              ],
              if (card.watchOuts.isNotEmpty) ...[
                _label(app.l('Watch out', 'ध्यान दें', 'लक्ष द्या')),
                _bullets(card.watchOuts),
              ],
              const SizedBox(height: 4),
              Wrap(
                spacing: 4,
                children: [
                  TextButton.icon(
                    key: Key('interested-${card.careerId}'),
                    icon: Icon(interested ? Icons.favorite : Icons.favorite_border, size: 18),
                    label: Text(app.l('Interested', 'मुझे पसंद है', 'मला आवडले')),
                    onPressed: interested ? null : () => _feedback(context, interested: true),
                  ),
                  TextButton.icon(
                    key: Key('not-fit-${card.careerId}'),
                    style: TextButton.styleFrom(foregroundColor: K.grey),
                    icon: const Icon(Icons.close, size: 18),
                    label: Text(app.l('Not for me', 'मेरे लिए नहीं', 'माझ्यासाठी नाही')),
                    onPressed: () => _feedback(context, interested: false),
                  ),
                  TextButton(
                    key: Key('open-${card.careerId}'),
                    onPressed: () => _open(context),
                    child: Text(app.l('All details', 'पूरी जानकारी', 'संपूर्ण माहिती')),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// One path in full: every route with this student's status, what you study, what you can become,
/// pay, free learning and sources. Everything here is from the checked catalogue.
class CareerPathScreen extends StatefulWidget {
  const CareerPathScreen({super.key, required this.careerId, required this.title});

  final String careerId;
  final String title;

  @override
  State<CareerPathScreen> createState() => _CareerPathScreenState();
}

class _CareerPathScreenState extends State<CareerPathScreen> {
  late Future<CareerPathData> _path;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final app = context.profileState;
    _path = app.api.getCareerPath(widget.careerId, lang: app.lang);
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: FutureBuilder<CareerPathData>(
              future: _path,
              builder: (context, snap) {
                final path = snap.data;
                return ListView(
                  padding: const EdgeInsets.only(bottom: 24),
                  children: [
                    ScreenHeader(en: widget.title, hi: widget.title, mr: widget.title),
                    Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 20),
                      child: snap.hasError
                          ? Text(
                              snap.error is ApiException ? (snap.error! as ApiException).message : '${snap.error}',
                              style: const TextStyle(color: K.red),
                            )
                          : path == null
                          ? const Center(child: CircularProgressIndicator())
                          : _PathBody(path: path, app: app),
                    ),
                  ],
                );
              },
            ),
          ),
        ),
      ),
    );
  }
}

class _PathBody extends StatelessWidget {
  const _PathBody({required this.path, required this.app});

  final CareerPathData path;
  final ProfileState app;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      Text(path.summary, style: const TextStyle(fontSize: 16, height: 1.4)),
      _label(app.l('Ways in', 'कैसे पहुँचें', 'कसे पोहोचाल')),
      for (final r in path.routes) ...[_RouteBox(route: r, app: app), const SizedBox(height: 10)],
      if (path.learn.isNotEmpty) ...[
        _label(app.l('What you study', 'क्या पढ़ेंगे', 'काय शिकाल')),
        _bullets(path.learn),
      ],
      if (path.ladder.isNotEmpty) ...[
        _label(app.l('What you can become', 'आगे क्या बन सकते हैं', 'पुढे काय बनू शकता')),
        Text(path.ladder.join('  ›  '), key: const Key('ladder'), style: const TextStyle(fontSize: 15)),
      ],
      _label(app.l('Pay', 'कमाई', 'पगार')),
      Row(
        children: [
          Flexible(child: Text('${path.payStart} ', style: const TextStyle(fontSize: 15))),
          PayBasis(basis: path.payBasis),
        ],
      ),
      if (path.payNote != null) Text(path.payNote!, style: const TextStyle(fontSize: 13, color: K.muted)),
      Text(
        '${app.l('Earning starts after', 'कमाई कब से', 'कमाई कधीपासून')}: ${path.earnAfter}',
        style: const TextStyle(fontSize: 14, color: K.muted),
      ),
      if (path.skillsNow.isNotEmpty) ...[
        _label(app.l('Start practising now', 'अभी से सीखें', 'आत्तापासून शिका')),
        _bullets(path.skillsNow),
      ],
      if (path.freeLearning.isNotEmpty || path.stateLink != null) ...[
        _label(app.l('Free learning and official links', 'मुफ़्त सीखना और सरकारी लिंक', 'मोफत शिक्षण आणि अधिकृत लिंक')),
        for (final l in [...path.freeLearning, ?path.stateLink]) _LinkRow(link: l),
      ],
      if (path.sources.isNotEmpty) ...[
        _label(app.l('Sources', 'स्रोत', 'स्रोत')),
        for (final s in path.sources) _LinkRow(link: s),
      ],
    ],
  );
}

class _RouteBox extends StatelessWidget {
  const _RouteBox({required this.route, required this.app});

  final RouteForMe route;
  final ProfileState app;

  @override
  Widget build(BuildContext context) => Container(
    key: Key('route-${route.id}'),
    padding: const EdgeInsets.all(14),
    decoration: BoxDecoration(
      color: K.surface,
      border: Border.all(color: K.line),
      borderRadius: BorderRadius.circular(16),
    ),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(route.label, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700)),
        const SizedBox(height: 6),
        StatusChip(status: route.status),
        for (final reason in route.reasons)
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Text(reason, style: const TextStyle(fontSize: 13, color: K.muted)),
          ),
        const SizedBox(height: 6),
        Text(
          '${whereLabel(app, route.where)} · ${route.duration} · ${costRange(route.costMin, route.costMax)}',
          style: const TextStyle(fontSize: 14),
        ),
        if (route.costNote != null) Text(route.costNote!, style: const TextStyle(fontSize: 13, color: K.muted)),
        if (route.steps.isNotEmpty) ...[const SizedBox(height: 6), _bullets(route.steps)],
        if (route.watchOuts.isNotEmpty) ...[
          _label(app.l('Watch out', 'ध्यान दें', 'लक्ष द्या')),
          _bullets(route.watchOuts),
        ],
      ],
    ),
  );
}

class _LinkRow extends StatelessWidget {
  const _LinkRow({required this.link});

  final LinkData link;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 6),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(link.name, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
        SelectableText(link.url, style: const TextStyle(fontSize: 13, color: K.blue)),
        if (link.checked != null) Text(link.checked!, style: const TextStyle(fontSize: 12, color: K.muted)),
      ],
    ),
  );
}
