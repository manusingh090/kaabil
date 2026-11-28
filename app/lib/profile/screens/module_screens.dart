// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/theme.dart';
import '../app.dart';
import '../ui.dart';

/// Mentor modules: short courses a mentor writes and sells. Students browse, buy (simulated payment in the
/// demo build) and read them; mentors write them and see sales and earnings.

void _push(BuildContext context, Widget screen) =>
    Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => screen));

void _say(BuildContext context, String text) =>
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

String _price(BuildContext context, int rupees) {
  final app = context.profileState;
  return rupees == 0 ? app.l('Free', 'मुफ़्त', 'मोफत') : '₹$rupees';
}

Widget _section(String text) => Padding(
  padding: const EdgeInsets.fromLTRB(20, 18, 20, 8),
  child: Text(text, style: K.display(18)),
);

Widget _empty(String text) => Padding(
  padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
  child: Text(text, style: K.small),
);

// ---------------------------------------------------------------- student

/// Students: modules on sale, those for paths in their plan first.
class ModulesScreen extends StatefulWidget {
  const ModulesScreen({super.key});

  @override
  State<ModulesScreen> createState() => _ModulesScreenState();
}

class _ModulesScreenState extends State<ModulesScreen> {
  List<ModuleData>? _modules;
  String? _error;
  bool _started = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started) return;
    _started = true;
    _load();
  }

  Future<void> _load() async {
    final app = context.profileState;
    try {
      final found = await app.api.browseModules(lang: app.lang);
      if (mounted) setState(() => _modules = found);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final modules = _modules;
    return Scaffold(
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: _load,
          child: ListView(
            padding: const EdgeInsets.only(bottom: 24),
            children: [
              ScreenHeader(
                en: 'Learn from mentors',
                hi: 'मेंटर से सीखें',
                mr: 'मार्गदर्शकांकडून शिका',
                below: Text(
                  app.l(
                    'Short courses written by mentors. Demo: paying is only shown, no money is taken.',
                    'मेंटर के लिखे छोटे कोर्स। डेमो: भुगतान सिर्फ़ दिखाया जाता है, पैसे नहीं कटते।',
                    'मार्गदर्शकांनी लिहिलेले छोटे कोर्स. डेमो: पैसे फक्त दाखवले जातात, घेतले जात नाहीत.',
                  ),
                  style: K.small,
                ),
              ),
              if (_error != null)
                _empty(_error!)
              else if (modules == null)
                const Padding(padding: EdgeInsets.all(30), child: Center(child: CircularProgressIndicator()))
              else if (modules.isEmpty)
                _empty(app.l('No modules yet.', 'अभी कोई मॉड्यूल नहीं।', 'अजून मॉड्यूल नाहीत.'))
              else
                for (final m in modules)
                  Padding(
                    padding: const EdgeInsets.fromLTRB(20, 0, 20, 10),
                    child: HomeTile(
                      key: Key('module-${m.id}'),
                      icon: m.owned ? Icons.menu_book : Icons.menu_book_outlined,
                      tint: m.fitsYourPlan ? K.blueTint : K.greyTint,
                      ink: m.fitsYourPlan ? K.blue : K.grey,
                      title: m.title,
                      subtitle: [
                        if (m.mentor != null) m.mentor!.name,
                        '${m.lessons.length} ${app.l('lessons', 'पाठ', 'धडे')}',
                        if (m.fitsYourPlan) app.l('fits your plan', 'आपकी योजना के लिए', 'तुमच्या योजनेसाठी'),
                      ].join(' · '),
                      tag: m.owned && !m.free ? app.l('Yours', 'आपका', 'तुमचे') : _price(context, m.price),
                      onTap: () async {
                        await Navigator.of(
                          context,
                        ).push(MaterialPageRoute<void>(builder: (_) => ModuleScreen(moduleId: m.id, first: m)));
                        _load();
                      },
                    ),
                  ),
            ],
          ),
        ),
      ),
    );
  }
}

/// One module: what it is, who wrote it, the lessons (locked until bought) and Buy.
class ModuleScreen extends StatefulWidget {
  const ModuleScreen({super.key, required this.moduleId, this.first});

  final String moduleId;
  final ModuleData? first;

  @override
  State<ModuleScreen> createState() => _ModuleScreenState();
}

class _ModuleScreenState extends State<ModuleScreen> {
  ModuleData? _module;
  bool _busy = false;
  bool _started = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started) return;
    _started = true;
    _module = widget.first;
    _load();
  }

  Future<void> _load() async {
    final app = context.profileState;
    try {
      final m = await app.api.moduleDetail(widget.moduleId, lang: app.lang);
      if (mounted) setState(() => _module = m);
    } on ApiException catch (e) {
      if (mounted) _say(context, e.message);
    }
  }

  Future<void> _buy() async {
    final app = context.profileState;
    final m = _module!;
    if (!m.free) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text(app.l('Buy for ₹${m.price}?', '₹${m.price} में खरीदें?', '₹${m.price} ला घ्यायचे?')),
          content: Text(
            app.l(
              'Demo build: the payment is only recorded, no money is taken.',
              'डेमो: भुगतान सिर्फ़ दर्ज होता है, पैसे नहीं कटते।',
              'डेमो: पैसे फक्त नोंदवले जातात, घेतले जात नाहीत.',
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(app.l('Cancel', 'रद्द', 'रद्द'))),
            FilledButton(
              key: const Key('confirm-buy'),
              onPressed: () => Navigator.pop(ctx, true),
              child: Text(app.l('Buy', 'खरीदें', 'घ्या')),
            ),
          ],
        ),
      );
      if (ok != true) return;
    }
    setState(() => _busy = true);
    try {
      final bought = await app.api.buyModule(m.id, lang: app.lang);
      if (!mounted) return;
      setState(() => _module = bought.module);
      _say(context, bought.note);
    } on ApiException catch (e) {
      if (mounted) _say(context, e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final m = _module;
    return Scaffold(
      body: SafeArea(
        child: m == null
            ? const Center(child: CircularProgressIndicator())
            : ListView(
                padding: const EdgeInsets.only(bottom: 24),
                children: [
                  ScreenHeader(
                    en: m.title,
                    hi: m.title,
                    mr: m.title,
                    below: Text(
                      [if (m.mentor != null) m.mentor!.name, if (m.mentor?.organisation != null) m.mentor!.organisation!.name]
                          .join(' · '),
                      style: K.small,
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 20),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        if (m.about.isNotEmpty) Text(m.about, style: K.body),
                        if (m.careerTitles.isNotEmpty) ...[
                          const SizedBox(height: 10),
                          Wrap(spacing: 6, runSpacing: 6, children: [for (final c in m.careerTitles) Tag(c, blue: true)]),
                        ],
                        const SizedBox(height: 14),
                        if (!m.owned)
                          FilledButton.icon(
                            key: const Key('buy-module'),
                            icon: const Icon(Icons.lock_open),
                            label: Text(
                              m.free
                                  ? app.l('Open for free', 'मुफ़्त खोलें', 'मोफत उघडा')
                                  : app.l('Buy for ₹${m.price}', '₹${m.price} में खरीदें', '₹${m.price} ला घ्या'),
                            ),
                            onPressed: _busy ? null : _buy,
                          )
                        else
                          Row(
                            key: const Key('module-owned'),
                            children: [
                              const Icon(Icons.check_circle, color: K.green),
                              const SizedBox(width: 6),
                              Text(app.l('The lessons are open', 'पाठ खुले हैं', 'धडे उघडे आहेत'), style: K.body),
                            ],
                          ),
                      ],
                    ),
                  ),
                  _section(app.l('Lessons', 'पाठ', 'धडे')),
                  for (final (i, lesson) in m.lessons.indexed)
                    Padding(
                      padding: const EdgeInsets.fromLTRB(20, 0, 20, 10),
                      child: Container(
                        key: Key('lesson-$i'),
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: K.surface,
                          border: Border.all(color: K.line),
                          borderRadius: BorderRadius.circular(16),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              children: [
                                Icon(lesson.locked ? Icons.lock_outline : Icons.menu_book, size: 18, color: K.muted),
                                const SizedBox(width: 6),
                                Expanded(
                                  child: Text('${i + 1}. ${lesson.title}', style: const TextStyle(fontWeight: FontWeight.w700)),
                                ),
                              ],
                            ),
                            if (!lesson.locked) ...[
                              const SizedBox(height: 6),
                              Text(lesson.body!, style: K.body),
                              if (lesson.link != null) ...[
                                const SizedBox(height: 4),
                                SelectableText(lesson.link!, style: const TextStyle(color: K.blue)),
                              ],
                            ],
                          ],
                        ),
                      ),
                    ),
                ],
              ),
      ),
    );
  }
}

// ---------------------------------------------------------------- mentor

/// Mentors: their modules, sales and what they earned; a button to write a new one.
class MentorModulesScreen extends StatefulWidget {
  const MentorModulesScreen({super.key});

  @override
  State<MentorModulesScreen> createState() => _MentorModulesScreenState();
}

class _MentorModulesScreenState extends State<MentorModulesScreen> {
  MentorModulesData? _data;
  String? _error;
  bool _started = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started) return;
    _started = true;
    _load();
  }

  Future<void> _load() async {
    final app = context.profileState;
    try {
      final data = await app.api.myModules(lang: app.lang);
      if (mounted) setState(() => _data = data);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _toggle(ModuleData m) async {
    final app = context.profileState;
    try {
      await app.api.updateModule(m.id, active: !m.active);
      await _load();
    } on ApiException catch (e) {
      if (mounted) _say(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final data = _data;
    return Scaffold(
      floatingActionButton: FloatingActionButton.extended(
        key: const Key('new-module'),
        icon: const Icon(Icons.add),
        label: Text(app.l('New module', 'नया मॉड्यूल', 'नवीन मॉड्यूल')),
        onPressed: () async {
          final made = await Navigator.of(
            context,
          ).push<bool>(MaterialPageRoute(builder: (_) => const ModuleEditorScreen()));
          if (made == true) _load();
        },
      ),
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: _load,
          child: ListView(
            padding: const EdgeInsets.only(bottom: 90),
            children: [
              const ScreenHeader(en: 'My modules', hi: 'मेरे मॉड्यूल', mr: 'माझे मॉड्यूल'),
              if (_error != null)
                _empty(_error!)
              else if (data == null)
                const Padding(padding: EdgeInsets.all(30), child: Center(child: CircularProgressIndicator()))
              else ...[
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  child: Container(
                    key: const Key('module-earnings'),
                    padding: const EdgeInsets.all(16),
                    decoration: BoxDecoration(color: K.greenTint, borderRadius: BorderRadius.circular(20)),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('₹${data.earned}', style: K.display(30, color: K.greenInk)),
                        Text(
                          app.l(
                            'Earned from ${data.sales.length} sales (you keep ${100 - data.kaabilSharePercent}%). Demo: not paid out.',
                            '${data.sales.length} बिक्री से कमाई (${100 - data.kaabilSharePercent}% आपका)। डेमो: भुगतान नहीं होता।',
                            '${data.sales.length} विक्रीतून कमाई (${100 - data.kaabilSharePercent}% तुमचे). डेमो: पैसे दिले जात नाहीत.',
                          ),
                          style: const TextStyle(color: K.greenInk),
                        ),
                      ],
                    ),
                  ),
                ),
                _section(app.l('Modules', 'मॉड्यूल', 'मॉड्यूल')),
                if (data.modules.isEmpty)
                  _empty(
                    app.l(
                      'Write your first module: a few short lessons on what you know best.',
                      'पहला मॉड्यूल लिखिए: जो आप सबसे अच्छा जानते हैं, उस पर कुछ छोटे पाठ।',
                      'पहिले मॉड्यूल लिहा: तुम्हाला जे सर्वात चांगले येते त्यावर काही छोटे धडे.',
                    ),
                  ),
                for (final m in data.modules)
                  Padding(
                    padding: const EdgeInsets.fromLTRB(20, 0, 20, 10),
                    child: Container(
                      key: Key('my-module-${m.id}'),
                      padding: const EdgeInsets.fromLTRB(16, 12, 8, 12),
                      decoration: BoxDecoration(
                        color: K.surface,
                        border: Border.all(color: K.line),
                        borderRadius: BorderRadius.circular(16),
                      ),
                      child: Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(m.title, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                                const SizedBox(height: 2),
                                Text(
                                  [
                                    _price(context, m.price),
                                    '${m.lessons.length} ${app.l('lessons', 'पाठ', 'धडे')}',
                                    '${m.sales} ${app.l('sold', 'बिके', 'विकले')}',
                                    '₹${m.earned}',
                                  ].join(' · '),
                                  style: K.small,
                                ),
                              ],
                            ),
                          ),
                          Column(
                            children: [
                              Switch(key: Key('module-active-${m.id}'), value: m.active, onChanged: (_) => _toggle(m)),
                              Text(m.active ? app.l('On sale', 'बिक्री पर', 'विक्रीस') : app.l('Off', 'बंद', 'बंद'), style: K.tiny),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),
                if (data.sales.isNotEmpty) ...[
                  _section(app.l('Sales', 'बिक्री', 'विक्री')),
                  for (final s in data.sales)
                    ListTile(
                      leading: const Icon(Icons.receipt_long_outlined),
                      title: Text('${s.studentName} · ${s.moduleTitle}'),
                      subtitle: Text('${_price(context, s.price)} · ${app.l('you', 'आप', 'तुम्ही')}: ₹${s.mentorRupees}'),
                    ),
                ],
              ],
            ],
          ),
        ),
      ),
    );
  }
}

/// Mentors: write a module. Title, what it is, price (0 = free) and one or more lessons.
class ModuleEditorScreen extends StatefulWidget {
  const ModuleEditorScreen({super.key});

  @override
  State<ModuleEditorScreen> createState() => _ModuleEditorScreenState();
}

class _LessonFields {
  final title = TextEditingController();
  final body = TextEditingController();
  final link = TextEditingController();

  void dispose() {
    title.dispose();
    body.dispose();
    link.dispose();
  }
}

class _ModuleEditorScreenState extends State<ModuleEditorScreen> {
  final _title = TextEditingController();
  final _about = TextEditingController();
  final _price = TextEditingController(text: '0');
  final _lessons = [_LessonFields()];
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _title.dispose();
    _about.dispose();
    _price.dispose();
    for (final l in _lessons) {
      l.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    final app = context.profileState;
    final lessons = [
      for (final l in _lessons)
        if (l.title.text.trim().isNotEmpty && l.body.text.trim().isNotEmpty)
          LessonData(title: l.title.text.trim(), body: l.body.text.trim(), link: l.link.text.trim().isEmpty ? null : l.link.text.trim()),
    ];
    final price = int.tryParse(_price.text.trim()) ?? -1;
    if (_title.text.trim().length < 3 || lessons.isEmpty || price < 0 || price > 5000) {
      setState(
        () => _error = app.l(
          'Give a title, at least one lesson with words, and a price from ₹0 to ₹5000.',
          'शीर्षक, शब्दों वाला कम से कम एक पाठ, और ₹0 से ₹5000 तक की कीमत दीजिए।',
          'शीर्षक, शब्द असलेला किमान एक धडा, आणि ₹0 ते ₹5000 किंमत द्या.',
        ),
      );
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await app.api.createModule(
        title: _title.text.trim(),
        about: _about.text.trim(),
        lang: app.lang,
        price: price,
        lessons: lessons,
      );
      if (mounted) Navigator.of(context).pop(true);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Scaffold(
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.only(bottom: 24),
          children: [
            const ScreenHeader(en: 'New module', hi: 'नया मॉड्यूल', mr: 'नवीन मॉड्यूल'),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  TextField(
                    key: const Key('module-title'),
                    controller: _title,
                    maxLength: 120,
                    decoration: InputDecoration(labelText: app.l('Title', 'शीर्षक', 'शीर्षक')),
                  ),
                  TextField(
                    key: const Key('module-about'),
                    controller: _about,
                    maxLength: 600,
                    maxLines: 2,
                    decoration: InputDecoration(labelText: app.l('What it teaches', 'यह क्या सिखाता है', 'हे काय शिकवते')),
                  ),
                  TextField(
                    key: const Key('module-price'),
                    controller: _price,
                    keyboardType: TextInputType.number,
                    inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                    decoration: InputDecoration(
                      labelText: app.l('Price in ₹ (0 = free)', 'कीमत ₹ में (0 = मुफ़्त)', 'किंमत ₹ मध्ये (0 = मोफत)'),
                    ),
                  ),
                  for (final (i, l) in _lessons.indexed) ...[
                    const SizedBox(height: 16),
                    Text('${app.l('Lesson', 'पाठ', 'धडा')} ${i + 1}', style: K.display(16)),
                    TextField(
                      key: Key('lesson-title-$i'),
                      controller: l.title,
                      maxLength: 120,
                      decoration: InputDecoration(labelText: app.l('Lesson title', 'पाठ का नाम', 'धड्याचे नाव')),
                    ),
                    TextField(
                      key: Key('lesson-body-$i'),
                      controller: l.body,
                      maxLength: 4000,
                      maxLines: 4,
                      decoration: InputDecoration(labelText: app.l('What the student reads', 'छात्र क्या पढ़ेंगे', 'विद्यार्थी काय वाचतील')),
                    ),
                    TextField(
                      key: Key('lesson-link-$i'),
                      controller: l.link,
                      decoration: InputDecoration(
                        labelText: app.l('Video or page link (optional)', 'वीडियो या पेज का लिंक (चाहें तो)', 'व्हिडिओ किंवा पानाची लिंक (हवी असल्यास)'),
                      ),
                    ),
                  ],
                  const SizedBox(height: 8),
                  if (_lessons.length < 20)
                    OutlinedButton.icon(
                      key: const Key('add-lesson'),
                      icon: const Icon(Icons.add),
                      label: Text(app.l('Add a lesson', 'पाठ जोड़ें', 'धडा जोडा')),
                      onPressed: () => setState(() => _lessons.add(_LessonFields())),
                    ),
                  if (_error != null) ...[
                    const SizedBox(height: 10),
                    Text(_error!, style: const TextStyle(color: K.red)),
                  ],
                  const SizedBox(height: 16),
                  FilledButton(
                    key: const Key('save-module'),
                    onPressed: _busy ? null : _save,
                    child: Text(app.l('Put on sale', 'बिक्री पर रखें', 'विक्रीस ठेवा')),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Opens [screen] from elsewhere (alerts).
void openModules(BuildContext context, {required bool mentor}) =>
    _push(context, mentor ? const MentorModulesScreen() : const ModulesScreen());
