// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/theme.dart';
import '../app.dart';
import '../state.dart';
import '../ui.dart';
import 'money_screens.dart' show SchemeStatusChip;
import 'mission_screens.dart';

/// Teacher view: a dark header and a bottom bar with Home (profiles to check, alerts), Students (everyone in
/// the teacher's classes, each opening a student page) and Class (join codes, new class).
/// A teacher only ever sees students in their own classes (the server enforces it).
class TeacherHomeScreen extends StatefulWidget {
  const TeacherHomeScreen({super.key});

  @override
  State<TeacherHomeScreen> createState() => _TeacherHomeScreenState();
}

class _TeacherHomeScreenState extends State<TeacherHomeScreen> {
  bool _loading = false;
  int _tab = 0;
  String? _classFilter;

  Future<void> _refresh() async {
    final app = context.profileState;
    setState(() => _loading = true);
    try {
      await app.refreshTeacher();
    } on ApiException catch (e) {
      if (mounted) _say(context, e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _newClass() async {
    final made = await showDialog<bool>(context: context, builder: (_) => const _NewClassDialog());
    if (made == true && mounted) {
      setState(() => _tab = 2); // show the new join code
      final app = context.profileState;
      _say(
        context,
        app.l(
          'Class made. Share the code with your students.',
          'कक्षा बन गई। कोड अपने छात्रों को दीजिए।',
          'वर्ग तयार झाला. कोड तुमच्या विद्यार्थ्यांना द्या.',
        ),
      );
    }
  }

  Widget _home(ProfileState app) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      if (app.classes.isEmpty) ...[_MakeClassCard(onTap: _newClass), const SizedBox(height: 16)],
      _SectionTitle(
        en: 'Profiles to check',
        hi: 'जाँचने के लिए प्रोफ़ाइल',
        mr: 'तपासायच्या प्रोफाइल',
        count: app.toCheck.length,
      ),
      const SizedBox(height: 8),
      if (app.toCheck.isEmpty)
        _Empty(app.l('Nothing to check right now.', 'अभी जाँचने को कुछ नहीं।', 'आत्ता तपासण्यासारखे काही नाही.'))
      else
        for (final p in app.toCheck) ...[_ToCheckTile(item: p), const SizedBox(height: 10)],
      const SizedBox(height: 16),
      _SectionTitle(
        en: 'Missions to sign',
        hi: 'साइन करने के लिए काम',
        mr: 'सही करायची कामे',
        count: app.missionsToSign.length,
      ),
      const SizedBox(height: 8),
      if (app.missionsToSign.isEmpty)
        _Empty(app.l('No mission photos waiting.', 'कोई काम की फ़ोटो बाकी नहीं।', 'कोणत्याही कामाचा फोटो बाकी नाही.'))
      else
        for (final m in app.missionsToSign) ...[_MissionToSignTile(item: m), const SizedBox(height: 10)],
      const SizedBox(height: 16),
      _SectionTitle(en: 'Alerts', hi: 'अलर्ट', mr: 'सूचना', count: app.alerts.length),
      const SizedBox(height: 8),
      if (app.alerts.isEmpty)
        _Empty(app.l('No alerts.', 'कोई अलर्ट नहीं।', 'कोणतीही सूचना नाही.'))
      else
        for (final a in app.alerts) ...[_AlertCard(item: a), const SizedBox(height: 10)],
    ],
  );

  Widget _students(ProfileState app) {
    final shown = [
      for (final s in app.students)
        if (_classFilter == null || s.classId == _classFilter) s,
    ];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const _SectionTitle(en: 'My students', hi: 'मेरे छात्र', mr: 'माझे विद्यार्थी', count: 0),
        const SizedBox(height: 8),
        if (app.classes.length > 1) ...[
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              ChoiceChip(
                key: const Key('filter-all'),
                label: Text(app.l('All', 'सभी', 'सर्व')),
                selected: _classFilter == null,
                onSelected: (_) => setState(() => _classFilter = null),
              ),
              for (final c in app.classes)
                ChoiceChip(
                  key: Key('filter-${c.id}'),
                  label: Text(c.name),
                  selected: _classFilter == c.id,
                  onSelected: (_) => setState(() => _classFilter = c.id),
                ),
            ],
          ),
          const SizedBox(height: 10),
        ],
        if (shown.isEmpty)
          _Empty(
            app.classes.isEmpty
                ? app.l(
                    'Make a class first, in the Class tab.',
                    'पहले "कक्षा" टैब में कक्षा बनाइए।',
                    'आधी "वर्ग" टॅबमध्ये वर्ग तयार करा.',
                  )
                : app.l(
                    'No students yet. Give them the join code from the Class tab.',
                    'अभी कोई छात्र नहीं। उन्हें "कक्षा" टैब से जुड़ने का कोड दीजिए।',
                    'अजून विद्यार्थी नाहीत. त्यांना "वर्ग" टॅबमधील कोड द्या.',
                  ),
          )
        else
          for (final s in shown) ...[_StudentTile(item: s), const SizedBox(height: 10)],
      ],
    );
  }

  Widget _classesTab(ProfileState app) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      if (app.classes.isEmpty)
        _MakeClassCard(onTap: _newClass)
      else ...[
        for (final c in app.classes) ...[_ClassCard(item: c), const SizedBox(height: 10)],
        Align(
          alignment: Alignment.centerLeft,
          child: TextButton.icon(
            key: const Key('new-class'),
            icon: const Icon(Icons.add),
            label: Text(app.l('Another class', 'एक और कक्षा', 'आणखी एक वर्ग')),
            onPressed: _newClass,
          ),
        ),
      ],
    ],
  );

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final name = app.me?.name ?? '';
    final hello = app.l('Namaste', 'नमस्ते', 'नमस्कार');
    final classLine = app.classes.map((c) => c.name).join(' · ');
    final waiting = app.toCheck.length + app.alerts.length;
    return Scaffold(
      body: Column(
        children: [
          // Dark header, as in the team's Teacher board.
          Container(
            color: K.night,
            child: SafeArea(
              bottom: false,
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 480),
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(20, 14, 20, 16),
                    child: Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                app.l('Teacher view', 'टीचर व्यू', 'शिक्षक दृश्य') +
                                    (app.lang == 'en' ? '' : ' · Teacher view'),
                                style: const TextStyle(fontSize: 13, color: K.nightMuted),
                              ),
                              Text(name.isEmpty ? '$hello!' : '$hello, $name', style: K.display(24, color: K.surface)),
                              if (classLine.isNotEmpty)
                                Text(
                                  classLine,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(fontSize: 13, color: K.nightLine),
                                ),
                            ],
                          ),
                        ),
                        RoundButton(
                          key: const Key('teacher-refresh'),
                          icon: Icons.refresh,
                          tooltip: app.l('Refresh', 'ताज़ा करें', 'रीफ्रेश करा'),
                          onPressed: _loading ? null : _refresh,
                        ),
                        const SizedBox(width: 8),
                        LanguageButton(app: app),
                        const SizedBox(width: 8),
                        RoundButton(
                          key: const Key('sign-out'),
                          icon: Icons.logout,
                          tooltip: app.l('Sign out', 'लॉग आउट', 'लॉग आउट'),
                          onPressed: app.signOut,
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
          Expanded(
            child: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 480),
                child: RefreshIndicator(
                  onRefresh: _refresh,
                  child: ListView(
                    padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
                    children: [
                      switch (_tab) {
                        1 => _students(app),
                        2 => _classesTab(app),
                        _ => _home(app),
                      },
                    ],
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
      // Bottom bar, as in the team's student boards: Home, Students, Class.
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        backgroundColor: K.surface,
        indicatorColor: K.blueTint,
        destinations: [
          NavigationDestination(
            key: const Key('tab-home'),
            icon: Badge(isLabelVisible: waiting > 0, label: Text('$waiting'), child: const Icon(Icons.home_outlined)),
            selectedIcon: const Icon(Icons.home, color: K.blue),
            label: app.l('Home', 'होम', 'होम'),
          ),
          NavigationDestination(
            key: const Key('tab-students'),
            icon: const Icon(Icons.groups_outlined),
            selectedIcon: const Icon(Icons.groups, color: K.blue),
            label: app.l('Students', 'छात्र', 'विद्यार्थी'),
          ),
          NavigationDestination(
            key: const Key('tab-class'),
            icon: const Icon(Icons.qr_code_2_outlined),
            selectedIcon: const Icon(Icons.qr_code_2, color: K.blue),
            label: app.l('Class', 'कक्षा', 'वर्ग'),
          ),
        ],
      ),
    );
  }
}

String _day(DateTime d) {
  final l = d.toLocal();
  return '${l.day.toString().padLeft(2, '0')}-${l.month.toString().padLeft(2, '0')}-${l.year}';
}

/// Know me status as words and colours, always with an icon.
(String, Color, Color, IconData) knowMeLook(ProfileState app, String status) => switch (status) {
  'verified' => (app.l('Verified', 'जाँचा गया', 'तपासले'), K.greenTint, K.green, Icons.verified),
  'waiting_teacher' => (
    app.l('Waiting for your check', 'आपकी जाँच बाकी', 'तुमची तपासणी बाकी'),
    K.amberTint,
    K.amber,
    Icons.hourglass_top,
  ),
  'changes_requested' => (app.l('Changes asked', 'बदलाव माँगे', 'बदल मागितले'), K.peach, K.peachInk, Icons.edit_note),
  _ => (app.l('Know me not done', '"मुझे जानो" बाकी', '"मला ओळखा" बाकी'), K.greyTint, K.grey, Icons.person_outline),
};

class _Chip extends StatelessWidget {
  const _Chip(this.text, {required this.bg, required this.ink, this.icon});

  final String text;
  final Color bg;
  final Color ink;
  final IconData? icon;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
    decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(12)),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        if (icon != null) ...[Icon(icon, size: 14, color: ink), const SizedBox(width: 4)],
        Flexible(
          child: Text(
            text,
            style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: ink),
          ),
        ),
      ],
    ),
  );
}

/// Path and scholarship progress in a few words.
List<Widget> _progressChips(ProfileState app, ClassStudentData s) => [
  if (s.pathCount > 0)
    _Chip(
      app.l('${s.pathCount} paths', '${s.pathCount} रास्ते', '${s.pathCount} मार्ग'),
      bg: K.blueTint,
      ink: K.blue,
      icon: Icons.map_outlined,
    ),
  if (s.moneyChecked)
    _Chip(
      app.l(
        '${s.eligible} eligible · ${s.notSure} maybe',
        '${s.eligible} पात्र · ${s.notSure} शायद',
        '${s.eligible} पात्र · ${s.notSure} कदाचित',
      ),
      bg: K.greenTint,
      ink: K.green,
      icon: Icons.currency_rupee,
    ),
];

/// One student in the list: initial, name, class or course and place, Know me status, progress, alerts.
class _StudentTile extends StatelessWidget {
  const _StudentTile({required this.item});

  final ClassStudentData item;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final s = item;
    final (label, bg, ink, icon) = knowMeLook(app, s.knowMe);
    final line = [?s.studiesLabel, ?s.place, if (s.className.isNotEmpty) s.className].join(' · ');
    return Material(
      key: Key('student-${s.studentId}'),
      color: K.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(18),
        side: const BorderSide(color: K.line),
      ),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute<void>(
            builder: (_) => StudentScreen(studentId: s.studentId, name: s.name),
          ),
        ),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              CircleAvatar(
                radius: 22,
                backgroundColor: K.blueTint,
                child: Text(
                  s.name.isEmpty ? '?' : s.name.characters.first.toUpperCase(),
                  style: const TextStyle(fontWeight: FontWeight.w700, color: K.blue),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(s.name, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                    if (line.isNotEmpty) Text(line, style: K.small),
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 6,
                      runSpacing: 6,
                      children: [
                        _Chip(label, bg: bg, ink: ink, icon: icon),
                        ..._progressChips(app, s),
                      ],
                    ),
                  ],
                ),
              ),
              if (s.openAlerts > 0)
                Badge(
                  key: Key('student-alerts-${s.studentId}'),
                  label: Text('${s.openAlerts}'),
                  child: const Icon(Icons.notifications_outlined, color: K.red),
                )
              else
                const Icon(Icons.chevron_right, color: K.muted),
            ],
          ),
        ),
      ),
    );
  }
}

/// One student for the teacher: Know me (with the check), paths, scholarship statuses and alerts.
/// Private answers and scholarship reasons stay with the student.
class StudentScreen extends StatefulWidget {
  const StudentScreen({super.key, required this.studentId, required this.name});

  final String studentId;
  final String name;

  @override
  State<StudentScreen> createState() => _StudentScreenState();
}

class _StudentScreenState extends State<StudentScreen> {
  ClassStudentDetail? _detail;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    final app = context.profileState;
    try {
      final d = await app.api.teacherStudent(widget.studentId);
      if (mounted) setState(() => _detail = d);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Widget _heading(String text) => Padding(
    padding: const EdgeInsets.only(top: 20, bottom: 8),
    child: Text(text, style: K.display(18)),
  );

  Widget _box(List<Widget> children) => Container(
    padding: const EdgeInsets.fromLTRB(16, 14, 16, 6),
    decoration: BoxDecoration(
      color: K.surface,
      border: Border.all(color: K.line),
      borderRadius: BorderRadius.circular(18),
    ),
    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: children),
  );

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final d = _detail;
    final s = d?.summary;
    final review = app.toCheck.where((p) => p.studentId == widget.studentId).firstOrNull;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: ListView(
              padding: const EdgeInsets.only(bottom: 24),
              children: [
                ScreenHeader(en: widget.name, hi: widget.name, mr: widget.name),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  child: d == null || s == null
                      ? (_error != null
                            ? Text(_error!, style: const TextStyle(color: K.red))
                            : const Center(child: CircularProgressIndicator()))
                      : Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Text(
                              [
                                ?s.studiesLabel,
                                ?s.place,
                                if (s.className.isNotEmpty) s.className,
                                '...${s.phoneLast4}',
                              ].join(' · '),
                              style: K.small,
                            ),
                            const SizedBox(height: 8),
                            Builder(
                              builder: (_) {
                                final (label, bg, ink, icon) = knowMeLook(app, s.knowMe);
                                return Wrap(
                                  spacing: 6,
                                  runSpacing: 6,
                                  children: [
                                    _Chip(label, bg: bg, ink: ink, icon: icon),
                                    ..._progressChips(app, s),
                                  ],
                                );
                              },
                            ),
                            if (review != null) ...[
                              const SizedBox(height: 12),
                              FilledButton.icon(
                                key: const Key('open-check'),
                                icon: const Icon(Icons.fact_check_outlined),
                                label: Text(app.l('Check this profile', 'यह प्रोफ़ाइल जाँचें', 'ही प्रोफाइल तपासा')),
                                onPressed: () async {
                                  await Navigator.of(
                                    context,
                                  ).push(MaterialPageRoute<void>(builder: (_) => ProfileCheckScreen(item: review)));
                                  if (mounted) await _load();
                                },
                              ),
                            ],
                            if (d.teacherNote != null && s.knowMe == 'changes_requested') ...[
                              const SizedBox(height: 10),
                              Text(
                                '${app.l('Your note', 'आपका नोट', 'तुमची नोंद')}: ${d.teacherNote}',
                                style: const TextStyle(color: K.peachInk, fontWeight: FontWeight.w600),
                              ),
                            ],
                            if (d.alerts.isNotEmpty) ...[
                              _heading(app.l('Alerts', 'अलर्ट', 'सूचना')),
                              for (final a in d.alerts) ...[
                                _AlertCard(item: a, onDone: _load),
                                const SizedBox(height: 8),
                              ],
                            ],
                            _heading(app.l('Know me', 'मुझे जानो', 'मला ओळखा')),
                            if (d.fields == null)
                              _Empty(app.l('Not done yet.', 'अभी नहीं किया।', 'अजून केले नाही.'))
                            else
                              _box([
                                _Field(app.l('Daily life', 'रोज़ का दिन', 'रोजचा दिवस'), text: d.fields!.dailyLife),
                                _Field(app.l('Skills', 'हुनर', 'कौशल्ये'), items: d.fields!.skills),
                                _Field(app.l('Interests', 'रुचियाँ', 'आवडी'), items: d.fields!.interests),
                                _Field(app.l('Goals', 'लक्ष्य', 'ध्येय'), items: d.fields!.goals),
                                _Field(
                                  app.l('Proud moment', 'गर्व का पल', 'अभिमानाचा क्षण'),
                                  text: d.fields!.proudMoment,
                                ),
                              ]),
                            _heading(app.l('Plan my path', 'मेरा रास्ता', 'माझा मार्ग')),
                            if (d.paths.isEmpty)
                              _Empty(app.l('No plan yet.', 'अभी कोई प्लान नहीं।', 'अजून प्लॅन नाही.'))
                            else
                              _box([
                                for (final p in d.paths)
                                  Padding(
                                    padding: const EdgeInsets.only(bottom: 8),
                                    child: Row(
                                      children: [
                                        Expanded(child: Text(p.title, style: const TextStyle(fontSize: 15))),
                                        Tag(switch (p.fit) {
                                          'strong' => app.l('Strong fit', 'बहुत मेल', 'खूप जुळते'),
                                          'good' => app.l('Good fit', 'अच्छा मेल', 'चांगले जुळते'),
                                          _ => app.l('Worth a look', 'देखने लायक', 'पाहण्यासारखे'),
                                        }, blue: p.fit != 'possible'),
                                      ],
                                    ),
                                  ),
                                if (d.planMadeAt != null)
                                  Padding(
                                    padding: const EdgeInsets.only(bottom: 8),
                                    child: Text(
                                      '${app.l('Made on', 'बना', 'तयार')}: ${_day(d.planMadeAt!)}',
                                      style: K.tiny,
                                    ),
                                  ),
                              ]),
                            _heading(app.l('Find money', 'पैसा ढूँढो', 'पैसे शोधा')),
                            if (d.schemes.isEmpty)
                              _Empty(app.l('Not checked yet.', 'अभी जाँच नहीं हुई।', 'अजून तपासले नाही.'))
                            else
                              _box([
                                for (final sc in d.schemes)
                                  Padding(
                                    padding: const EdgeInsets.only(bottom: 8),
                                    child: Row(
                                      children: [
                                        Expanded(
                                          child: Column(
                                            crossAxisAlignment: CrossAxisAlignment.start,
                                            children: [
                                              Text(sc.shortName, style: const TextStyle(fontSize: 15)),
                                              if (sc.needsTeacherCheck)
                                                Text(
                                                  app.l(
                                                    'Needs your check with the student',
                                                    'छात्र के साथ आपकी जाँच चाहिए',
                                                    'विद्यार्थ्यासोबत तुमची तपासणी हवी',
                                                  ),
                                                  style: const TextStyle(fontSize: 12, color: K.amberInk),
                                                ),
                                            ],
                                          ),
                                        ),
                                        SchemeStatusChip(status: SchemeStatus.parse(sc.status)),
                                      ],
                                    ),
                                  ),
                                Padding(
                                  padding: const EdgeInsets.only(bottom: 8),
                                  child: Text(
                                    app.l(
                                      'Reasons stay with the student: they can show private details like income.',
                                      'कारण छात्र के पास रहते हैं: उनमें आय जैसी निजी जानकारी हो सकती है।',
                                      'कारणे विद्यार्थ्याकडे राहतात: त्यात उत्पन्नासारखी खाजगी माहिती असू शकते.',
                                    ),
                                    style: K.tiny,
                                  ),
                                ),
                              ]),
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

void _say(BuildContext context, String text) =>
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

class _SectionTitle extends StatelessWidget {
  const _SectionTitle({required this.en, required this.hi, required this.mr, required this.count});

  final String en;
  final String hi;
  final String mr;
  final int count;

  @override
  Widget build(BuildContext context) => Row(
    children: [
      Expanded(child: Bi(en, hi, mr, style: K.display(20))),
      if (count > 0)
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
          decoration: BoxDecoration(color: K.amberTint, borderRadius: BorderRadius.circular(12)),
          child: Text(
            '$count',
            style: const TextStyle(fontWeight: FontWeight.w700, color: K.amberInk),
          ),
        ),
    ],
  );
}

class _Empty extends StatelessWidget {
  const _Empty(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(16),
    decoration: BoxDecoration(
      color: K.surface,
      border: Border.all(color: K.line),
      borderRadius: BorderRadius.circular(20),
    ),
    child: Text(text, style: K.small),
  );
}

/// Before the first class: one blue card that opens the "new class" form.
class _MakeClassCard extends StatelessWidget {
  const _MakeClassCard({required this.onTap});

  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Material(
      key: const Key('make-class'),
      color: K.blue,
      borderRadius: BorderRadius.circular(24),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(20),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      app.l('Make your class', 'अपनी कक्षा बनाइए', 'तुमचा वर्ग तयार करा'),
                      style: K.display(22, color: K.surface, height: 1.2),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      app.l(
                        'You get a code. Students enter it on their Home screen to join.',
                        'आपको एक कोड मिलेगा। छात्र उसे अपनी होम स्क्रीन पर डालकर जुड़ेंगे।',
                        'तुम्हाला एक कोड मिळेल. विद्यार्थी तो होम स्क्रीनवर टाकून सामील होतील.',
                      ),
                      style: const TextStyle(fontSize: 14, color: K.nightLine),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 16),
              Container(
                width: 64,
                height: 64,
                decoration: BoxDecoration(
                  color: K.saffron,
                  shape: BoxShape.circle,
                  border: Border.all(color: K.surface, width: 4),
                ),
                child: const Icon(Icons.add, size: 30, color: K.ink),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// One class with its join code, large enough to read out or write on the board.
class _ClassCard extends StatelessWidget {
  const _ClassCard({required this.item});

  final ClassData item;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Container(
      key: Key('class-${item.id}'),
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(color: K.blue, borderRadius: BorderRadius.circular(24)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(item.name, style: K.display(20, color: K.surface)),
          Text(item.institution, style: const TextStyle(fontSize: 14, color: K.nightLine)),
          const SizedBox(height: 14),
          Text(
            app.l('Join code', 'जुड़ने का कोड', 'सामील होण्याचा कोड'),
            style: const TextStyle(fontSize: 13, color: K.nightLine),
          ),
          Row(
            children: [
              Expanded(
                child: SelectableText(
                  item.joinCode,
                  key: const Key('join-code'),
                  style: K.display(34, color: K.saffron).copyWith(letterSpacing: 4),
                ),
              ),
              IconButton(
                key: const Key('copy-code'),
                tooltip: app.l('Copy code', 'कोड कॉपी करें', 'कोड कॉपी करा'),
                color: K.surface,
                icon: const Icon(Icons.copy),
                onPressed: () async {
                  await Clipboard.setData(ClipboardData(text: item.joinCode));
                  if (context.mounted) _say(context, app.l('Code copied', 'कोड कॉपी हुआ', 'कोड कॉपी झाला'));
                },
              ),
            ],
          ),
          const SizedBox(height: 4),
          Text(
            item.studentCount == 1
                ? app.l('1 student joined', '1 छात्र जुड़ा', '1 विद्यार्थी सामील')
                : app.l(
                    '${item.studentCount} students joined',
                    '${item.studentCount} छात्र जुड़े',
                    '${item.studentCount} विद्यार्थी सामील',
                  ),
            style: const TextStyle(fontSize: 14, color: K.surface, fontWeight: FontWeight.w600),
          ),
        ],
      ),
    );
  }
}

class _NewClassDialog extends StatefulWidget {
  const _NewClassDialog();

  @override
  State<_NewClassDialog> createState() => _NewClassDialogState();
}

class _NewClassDialogState extends State<_NewClassDialog> {
  final _name = TextEditingController();
  final _institution = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _name.dispose();
    _institution.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final app = context.profileState;
    if (_name.text.trim().isEmpty || _institution.text.trim().isEmpty) {
      setState(() => _error = app.l('Fill in both.', 'दोनों भरिए।', 'दोन्ही भरा.'));
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await app.createClass(_name.text.trim(), _institution.text.trim());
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
    return AlertDialog(
      title: Text(app.l('New class', 'नई कक्षा', 'नवीन वर्ग')),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextField(
            key: const Key('class-name'),
            controller: _name,
            maxLength: 80,
            decoration: InputDecoration(
              labelText: app.l('Class name', 'कक्षा का नाम', 'वर्गाचे नाव'),
              hintText: 'B.Com 2nd year, 2026-27',
            ),
          ),
          TextField(
            key: const Key('class-institution'),
            controller: _institution,
            maxLength: 120,
            decoration: InputDecoration(labelText: app.l('School or college', 'स्कूल या कॉलेज', 'शाळा किंवा कॉलेज')),
            onSubmitted: (_) => _save(),
          ),
          if (_error != null) Text(_error!, style: const TextStyle(color: K.red)),
        ],
      ),
      actions: [
        TextButton(
          onPressed: _busy ? null : () => Navigator.of(context).pop(false),
          child: Text(app.l('Cancel', 'रद्द करें', 'रद्द करा')),
        ),
        FilledButton(
          key: const Key('class-save'),
          onPressed: _busy ? null : _save,
          child: Text(app.l('Make class', 'कक्षा बनाएँ', 'वर्ग तयार करा')),
        ),
      ],
    );
  }
}

/// One profile waiting for the teacher's check. Opens the full profile.
class _ToCheckTile extends StatelessWidget {
  const _ToCheckTile({required this.item});

  final ProfileReviewData item;

  @override
  Widget build(BuildContext context) {
    final card = item.card;
    final line = [if (card?.studies != null) card!.studies!, if (item.className.isNotEmpty) item.className].join(' · ');
    return HomeTile(
      key: Key('check-${item.studentId}'),
      icon: Icons.fact_check_outlined,
      tint: K.amberTint,
      ink: K.amber,
      title: item.name,
      subtitle: line.isEmpty ? null : line,
      onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => ProfileCheckScreen(item: item))),
    );
  }
}

class _MissionToSignTile extends StatelessWidget {
  const _MissionToSignTile({required this.item});

  final MissionReviewData item;

  @override
  Widget build(BuildContext context) => HomeTile(
    key: Key('sign-${item.taskId}'),
    icon: item.flags.isEmpty ? Icons.handyman_outlined : Icons.warning_amber_rounded,
    tint: K.amberTint,
    ink: K.amber,
    title: '${item.studentName} · ${item.title}',
    subtitle: item.flags.isEmpty ? item.className : item.flags.first,
    onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => MissionSignScreen(item: item))),
  );
}

class _AlertCard extends StatefulWidget {
  const _AlertCard({required this.item, this.onDone});

  final AlertData item;

  /// Called after the alert is closed (the student page reloads).
  final Future<void> Function()? onDone;

  @override
  State<_AlertCard> createState() => _AlertCardState();
}

class _AlertCardState extends State<_AlertCard> {
  bool _busy = false;

  Future<void> _close() async {
    final app = context.profileState;
    setState(() => _busy = true);
    try {
      await app.closeAlert(widget.item.id);
      await widget.onDone?.call();
    } on ApiException catch (e) {
      if (mounted) _say(context, e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final a = widget.item;
    final (icon, tint, ink, label) = switch (a.kind) {
      'distress' => (
        Icons.priority_high,
        const Color(0xFFFDE4E1),
        K.red,
        app.l('Check on this student', 'इस छात्र से बात करें', 'या विद्यार्थ्याशी बोला'),
      ),
      'profile_to_verify' => (
        Icons.fact_check_outlined,
        K.amberTint,
        K.amber,
        app.l('Profile to check', 'प्रोफ़ाइल जाँचें', 'प्रोफाइल तपासा'),
      ),
      'mission_to_sign' => (
        Icons.handyman_outlined,
        K.amberTint,
        K.amber,
        app.l('Mission to sign', 'काम साइन करें', 'काम सही करा'),
      ),
      _ => (
        Icons.currency_rupee,
        K.greenTint,
        K.green,
        app.l('Scholarship check', 'छात्रवृत्ति जाँच', 'शिष्यवृत्ती तपासणी'),
      ),
    };
    return Container(
      key: Key('alert-${a.id}'),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: K.surface,
        border: Border.all(color: K.line),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        children: [
          Container(
            width: 48,
            height: 48,
            decoration: BoxDecoration(color: tint, borderRadius: BorderRadius.circular(14)),
            child: Icon(icon, color: ink),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('$label · ${a.studentName}', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                Text(a.detail, style: K.small),
              ],
            ),
          ),
          TextButton(
            key: Key('close-${a.id}'),
            onPressed: _busy ? null : _close,
            child: Text(app.l('Done', 'हो गया', 'झाले')),
          ),
        ],
      ),
    );
  }
}

/// A student's whole profile, with Verify and Ask for changes.
class ProfileCheckScreen extends StatefulWidget {
  const ProfileCheckScreen({super.key, required this.item});

  final ProfileReviewData item;

  @override
  State<ProfileCheckScreen> createState() => _ProfileCheckScreenState();
}

class _ProfileCheckScreenState extends State<ProfileCheckScreen> {
  bool _busy = false;

  Future<void> _decide({required bool verify}) async {
    final app = context.profileState;
    String? note;
    if (!verify) {
      note = await showDialog<String>(context: context, builder: (_) => const _NoteDialog());
      if (note == null || !mounted) return;
    }
    setState(() => _busy = true);
    try {
      await app.checkProfile(widget.item.studentId, verify: verify, note: note);
      if (!mounted) return;
      _say(
        context,
        verify
            ? app.l('Verified. The card now shows it.', 'जाँच हो गई। कार्ड पर अब दिखेगा।', 'तपासले. कार्डवर आता दिसेल.')
            : app.l('Sent back to the student.', 'छात्र को वापस भेजा।', 'विद्यार्थ्याला परत पाठवले.'),
      );
      Navigator.of(context).pop();
    } on ApiException catch (e) {
      if (mounted) _say(context, e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final p = widget.item;
    final f = p.fields;
    final card = p.card;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: ListView(
              padding: const EdgeInsets.only(bottom: 24),
              children: [
                const ScreenHeader(en: 'Check profile', hi: 'प्रोफ़ाइल जाँचें', mr: 'प्रोफाइल तपासा'),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(p.name, style: K.display(24)),
                      Text(
                        [
                          if (card?.studies != null) card!.studies!,
                          if (card?.place != null) card!.place!,
                          if (p.className.isNotEmpty) p.className,
                        ].join(' · '),
                        style: K.small,
                      ),
                      const SizedBox(height: 12),
                      Text(
                        app.l(
                          'Check that this matches what you know of the student. The Kaabil Card shows '
                              '"verified" once you agree.',
                          'देखिए कि यह छात्र के बारे में आपकी जानकारी से मेल खाता है। आपके मानने पर काबिल कार्ड '
                              'पर "जाँचा गया" दिखेगा।',
                          'हे विद्यार्थ्याबद्दल तुमच्या माहितीशी जुळते का ते पाहा. तुम्ही मान्य केल्यावर काबिल '
                              'कार्डवर "तपासले" दिसेल.',
                        ),
                        style: K.body,
                      ),
                      const SizedBox(height: 12),
                      Container(
                        padding: const EdgeInsets.fromLTRB(16, 16, 16, 4),
                        decoration: BoxDecoration(
                          color: K.surface,
                          border: Border.all(color: K.line),
                          borderRadius: BorderRadius.circular(20),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            _Field(app.l('Daily life', 'रोज़ का दिन', 'रोजचा दिवस'), text: f.dailyLife),
                            _Field(app.l('Skills', 'हुनर', 'कौशल्ये'), items: f.skills),
                            _Field(app.l('Interests', 'रुचियाँ', 'आवडी'), items: f.interests),
                            _Field(app.l('Goals', 'लक्ष्य', 'ध्येय'), items: f.goals),
                            _Field(app.l('Proud moment', 'गर्व का पल', 'अभिमानाचा क्षण'), text: f.proudMoment),
                          ],
                        ),
                      ),
                      const SizedBox(height: 20),
                      FilledButton.icon(
                        key: const Key('verify'),
                        icon: const Icon(Icons.verified),
                        label: Text(app.l('Verify', 'सही है, जाँच पूरी', 'बरोबर, तपासणी पूर्ण')),
                        onPressed: _busy ? null : () => _decide(verify: true),
                      ),
                      const SizedBox(height: 8),
                      OutlinedButton.icon(
                        key: const Key('ask-changes'),
                        icon: const Icon(Icons.edit_note),
                        label: Text(app.l('Ask for changes', 'बदलाव माँगें', 'बदल मागा')),
                        onPressed: _busy ? null : () => _decide(verify: false),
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

class _Field extends StatelessWidget {
  const _Field(this.label, {this.text, this.items = const []});

  final String label;
  final String? text;
  final List<String> items;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 12),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: K.muted),
        ),
        const SizedBox(height: 4),
        if (items.isNotEmpty)
          Wrap(spacing: 6, runSpacing: 6, children: [for (final i in items) Tag(i)])
        else
          Text((text?.trim().isEmpty ?? true) ? '-' : text!, style: K.body),
      ],
    ),
  );
}

/// Asks what the student should change. Returns the note, or null when cancelled.
class _NoteDialog extends StatefulWidget {
  const _NoteDialog();

  @override
  State<_NoteDialog> createState() => _NoteDialogState();
}

class _NoteDialogState extends State<_NoteDialog> {
  final _note = TextEditingController();

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return AlertDialog(
      title: Text(app.l('What should change?', 'क्या बदलना है?', 'काय बदलायचे?')),
      content: TextField(
        key: const Key('note'),
        controller: _note,
        maxLength: 300,
        maxLines: 3,
        autofocus: true,
        decoration: InputDecoration(
          hintText: app.l('The student sees this note.', 'छात्र यह नोट देखेगा।', 'विद्यार्थ्याला ही नोंद दिसेल.'),
        ),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.of(context).pop(), child: Text(app.l('Cancel', 'रद्द करें', 'रद्द करा'))),
        ValueListenableBuilder(
          valueListenable: _note,
          builder: (context, value, _) => FilledButton(
            key: const Key('send-note'),
            onPressed: value.text.trim().isEmpty ? null : () => Navigator.of(context).pop(value.text.trim()),
            child: Text(app.l('Send', 'भेजें', 'पाठवा')),
          ),
        ),
      ],
    );
  }
}
