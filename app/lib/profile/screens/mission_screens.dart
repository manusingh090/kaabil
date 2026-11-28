import 'dart:typed_data';

import 'package:flutter/foundation.dart' show kIsWeb;
// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/theme.dart';
import '../app.dart';
import '../location.dart';
import '../state.dart';
import '../ui.dart';
import 'mentor_screens.dart';
import 'jobs_screen.dart';

/// Village Missions for students: real village tasks with photo proof, signed by their mentor, which
/// earn a Proof of Skill on the Kaabil Card and ₹70 (CSR-funded). Mentors sign them in
/// [MissionSignScreen].

void _say(BuildContext context, String text) =>
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

/// Status of the student's own mission: always an icon plus a word.
class MissionStatus extends StatelessWidget {
  const MissionStatus({super.key, required this.status});

  final String? status;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final (icon, tint, ink, label) = switch (status) {
      'approved' => (
        Icons.verified,
        K.greenTint,
        K.greenInk,
        app.l('Done and signed', 'पूरा, मेंटर ने माना', 'पूर्ण, मार्गदर्शकांनी मान्य केले'),
      ),
      'submitted' => (
        Icons.hourglass_top,
        K.amberTint,
        K.amberInk,
        app.l('Mentor is checking', 'मेंटर जाँच रहे हैं', 'मार्गदर्शक तपासत आहेत'),
      ),
      'redo' => (
        Icons.replay,
        const Color(0xFFFDE4E1),
        K.red,
        app.l('New photo needed', 'नई फ़ोटो चाहिए', 'नवीन फोटो हवा'),
      ),
      'accepted' => (Icons.directions_walk, K.blueTint, K.blue, app.l('In progress', 'चल रहा है', 'सुरू आहे')),
      _ => (Icons.add_task, K.greyTint, K.grey, app.l('Open', 'खुला', 'उपलब्ध')),
    };
    return Container(
      key: Key('mission-status-${status ?? 'open'}'),
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(color: tint, borderRadius: BorderRadius.circular(20)),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 15, color: ink),
          const SizedBox(width: 4),
          Flexible(
            child: Text(
              label,
              style: TextStyle(fontSize: 12.5, color: ink, fontWeight: FontWeight.w700),
            ),
          ),
        ],
      ),
    );
  }
}

/// The list: what the student earned, then their missions, then open ones.
class MissionsScreen extends StatefulWidget {
  const MissionsScreen({super.key});

  @override
  State<MissionsScreen> createState() => _MissionsScreenState();
}

class _MissionsScreenState extends State<MissionsScreen> {
  VillageMissionsData? _data;
  String? _error;
  String? _lang;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final lang = context.profileState.lang;
    if (lang != _lang) {
      _lang = lang;
      _load();
    }
  }

  Future<void> _load() async {
    final app = context.profileState;
    try {
      final data = await app.api.villageMissions(lang: app.lang);
      if (mounted) {
        setState(() {
          _data = data;
          _error = null;
        });
      }
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _open(VillageMission m) async {
    await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => MissionScreen(mission: m)));
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final data = _data;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: RefreshIndicator(
              onRefresh: _load,
              child: ListView(
                padding: const EdgeInsets.only(bottom: 24),
                children: [
                  ScreenHeader(
                    en: 'Village Missions',
                    hi: 'गाँव के काम',
                    mr: 'गावातील कामे',
                    below: Text(
                      app.l(
                        'Real work for your village. Your mentor checks the photo; you get a Proof of Skill and money.',
                        'अपने गाँव के लिए असली काम। मेंटर फ़ोटो जाँचते हैं; आपको हुनर का सबूत और पैसे मिलते हैं।',
                        'तुमच्या गावासाठी खरे काम. मार्गदर्शक फोटो तपासतात; तुम्हाला कौशल्याचा पुरावा आणि पैसे मिळतात.',
                      ),
                      style: K.small,
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 20),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        OutlinedButton.icon(
                          icon: const Icon(Icons.storefront_outlined),
                          label: Text(app.l('Available jobs', 'उपलब्ध नौकरियाँ', 'उपलब्ध नोकऱ्या')),
                          onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(
                            builder: (_) => const JobsScreen(),
                          )),
                        ),
                        const SizedBox(height: 12),
                        if (data == null && _error == null)
                          const Padding(
                            padding: EdgeInsets.all(32),
                            child: Center(child: CircularProgressIndicator()),
                          ),
                        if (_error != null) Text(_error!, style: const TextStyle(color: K.red)),
                        if (data != null) ...[
                          _Earnings(earnings: data.earnings),
                          if (!data.hasMentor) ...[const SizedBox(height: 10), const _NeedsMentor()],
                          const SizedBox(height: 16),
                          for (final m in data.missions) ...[
                            _MissionTile(mission: m, onTap: () => _open(m)),
                            const SizedBox(height: 10),
                          ],
                        ],
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _Earnings extends StatelessWidget {
  const _Earnings({required this.earnings});

  final MissionEarnings earnings;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Container(
      key: const Key('mission-earnings'),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(color: K.blue, borderRadius: BorderRadius.circular(24)),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(app.l('You earned', 'आपकी कमाई', 'तुमची कमाई'), style: const TextStyle(color: K.nightLine)),
                Text('₹${earnings.total}', style: K.display(32, color: K.surface)),
                Text(
                  app.l(
                    '${earnings.approved} missions signed by your mentor',
                    'मेंटर ने ${earnings.approved} काम माने',
                    'मार्गदर्शकांनी ${earnings.approved} कामे मान्य केली',
                  ),
                  style: const TextStyle(color: K.nightLine, fontSize: 13),
                ),
                if (earnings.heldForGuardian > 0)
                  Text(
                    app.l(
                      '₹${earnings.heldForGuardian} kept safe for your parent or guardian until you are 18',
                      '₹${earnings.heldForGuardian} 18 साल का होने तक माता-पिता/अभिभावक के लिए सुरक्षित',
                      '₹${earnings.heldForGuardian} 18 वर्षांचे होईपर्यंत पालकांसाठी सुरक्षित',
                    ),
                    key: const Key('held-for-guardian'),
                    style: const TextStyle(color: K.saffron, fontSize: 13, fontWeight: FontWeight.w600),
                  ),
              ],
            ),
          ),
          const Icon(Icons.savings_outlined, size: 40, color: K.saffron),
        ],
      ),
    );
  }
}

/// Missions need a mentor to sign them: a way to the Mentors screen to join a group.
class _NeedsMentor extends StatelessWidget {
  const _NeedsMentor();

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Container(
      key: const Key('missions-need-mentor'),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(color: K.amberTint, borderRadius: BorderRadius.circular(20)),
      child: Row(
        children: [
          const Icon(Icons.groups_outlined, color: K.amber),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              _needsMentorText(app),
              style: const TextStyle(color: K.amberInk),
            ),
          ),
          TextButton(
            key: const Key('find-mentor'),
            onPressed: () =>
                Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const MentorsScreen())),
            child: Text(app.l('Mentors', 'मेंटर', 'मार्गदर्शक')),
          ),
        ],
      ),
    );
  }
}

String _needsMentorText(ProfileState app) => app.l(
  "Join a mentor's group first: your mentor checks every mission.",
  'पहले किसी मेंटर के ग्रुप से जुड़ें: हर काम मेंटर जाँचते हैं।',
  'आधी एखाद्या मार्गदर्शकाच्या गटात सामील व्हा: प्रत्येक काम मार्गदर्शक तपासतात.',
);

class _MissionTile extends StatelessWidget {
  const _MissionTile({required this.mission, required this.onTap});

  final VillageMission mission;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Material(
      key: Key('mission-${mission.id}'),
      color: K.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(20),
        side: const BorderSide(color: K.line),
      ),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: Text(mission.title, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
                  ),
                  const SizedBox(width: 8),
                  Text('₹${mission.pay.student}', style: K.display(20, color: K.green)),
                ],
              ),
              const SizedBox(height: 4),
              Text(mission.why, style: K.small),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 6,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  MissionStatus(status: mission.status),
                  Tag(mission.skill, blue: true),
                  Text(
                    app.l(
                      'about ${mission.minutes} min',
                      'लगभग ${mission.minutes} मिनट',
                      'सुमारे ${mission.minutes} मिनिटे',
                    ),
                    style: K.tiny,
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

/// One mission: why it matters, the steps, where the money goes, and the next action.
class MissionScreen extends StatefulWidget {
  const MissionScreen({super.key, required this.mission, this.locator});

  final VillageMission mission;

  /// Where the phone is when the proof is sent; tests pass a fake.
  final Locator? locator;

  @override
  State<MissionScreen> createState() => _MissionScreenState();
}

class _MissionScreenState extends State<MissionScreen> {
  late VillageMission _m = widget.mission;
  bool _busy = false;

  Future<void> _accept() async {
    final app = context.profileState;
    setState(() => _busy = true);
    try {
      final m = await app.api.acceptVillageMission(_m.id, lang: app.lang);
      if (mounted) setState(() => _m = m);
    } on ApiException catch (e) {
      if (mounted) {
        _say(
          context,
          e.code == 'join_mentor_first'
              ? _needsMentorText(app)
              : e.message,
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _sendPhoto(ImageSource source) async {
    final app = context.profileState;
    // Full size, so the photo keeps its own record of place and time for the Proof Checker.
    final XFile? file;
    try {
      file = await ImagePicker().pickImage(source: source, requestFullMetadata: true);
    } catch (_) {
      if (mounted) _say(context, app.l('Could not get the photo', 'फ़ोटो नहीं ले पाए', 'फोटो घेता आला नाही'));
      return;
    }
    if (file == null) return;
    setState(() => _busy = true);
    try {
      // Where the phone is now: the Proof Checker uses it when the photo carries no location of its own
      // (browsers and chat apps often strip it). The student can say no; the photo still goes.
      final where = (widget.locator ?? Locator()).fix();
      final bytes = await file.readAsBytes();
      final here = await where;
      await app.api.sendMissionProof(
        _m.id,
        bytes,
        filename: file.name.isEmpty ? 'proof.jpg' : file.name,
        lat: here?.lat,
        lng: here?.lon,
        accuracyM: here?.accuracyM,
      );
      final fresh = await app.api.villageMissions(lang: app.lang);
      final mine = fresh.missions.where((m) => m.id == _m.id);
      if (mounted) {
        setState(() => _m = mine.isEmpty ? _m : mine.first);
        _say(
          context,
          app.l('Sent. Your mentor will check it.', 'भेज दिया। मेंटर इसे जाँचेंगे।', 'पाठवले. मार्गदर्शक ते तपासतील.'),
        );
      }
    } on ApiException catch (e) {
      if (mounted) _say(context, e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final m = _m;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: ListView(
              padding: const EdgeInsets.only(bottom: 24),
              children: [
                const ScreenHeader(en: 'Mission', hi: 'काम', mr: 'काम'),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(m.title, style: K.display(24)),
                      const SizedBox(height: 6),
                      Text(m.why, style: K.body),
                      const SizedBox(height: 10),
                      Align(
                        alignment: Alignment.centerLeft,
                        child: MissionStatus(status: m.status),
                      ),
                      if (m.status == 'redo' && (m.mentorNote?.isNotEmpty ?? false)) ...[
                        const SizedBox(height: 10),
                        Container(
                          key: const Key('mission-mentor-note'),
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(color: K.amberTint, borderRadius: BorderRadius.circular(16)),
                          child: Text(
                            '${app.l('Your mentor says', 'मेंटर का कहना है', 'मार्गदर्शक म्हणतात')}: ${m.mentorNote}',
                            style: const TextStyle(color: K.amberInk),
                          ),
                        ),
                      ],
                      const SizedBox(height: 18),
                      Bi('Steps', 'क्या करना है', 'काय करायचे', style: K.display(18)),
                      const SizedBox(height: 8),
                      for (final (i, step) in m.steps.indexed)
                        Padding(
                          padding: const EdgeInsets.only(bottom: 8),
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              CircleAvatar(
                                radius: 13,
                                backgroundColor: K.peach,
                                child: Text('${i + 1}', style: const TextStyle(color: K.peachInk, fontSize: 13)),
                              ),
                              const SizedBox(width: 10),
                              Expanded(child: Text(step, style: K.body)),
                            ],
                          ),
                        ),
                      const SizedBox(height: 10),
                      _PaySplit(pay: m.pay, fundedBy: m.fundedBy),
                      const SizedBox(height: 10),
                      Text(
                        app.l(
                          'Stay safe: go with an adult or a friend. Avoid people\'s faces in the photo.',
                          'सुरक्षित रहें: किसी बड़े या दोस्त के साथ जाएँ। फ़ोटो में लोगों के चेहरे न लें।',
                          'सुरक्षित राहा: मोठ्या व्यक्तीसोबत किंवा मित्रासोबत जा. फोटोमध्ये लोकांचे चेहरे टाळा.',
                        ),
                        style: K.small,
                      ),
                      const SizedBox(height: 18),
                      if (m.status == null)
                        FilledButton.icon(
                          key: const Key('accept-mission'),
                          onPressed: _busy ? null : _accept,
                          icon: const Icon(Icons.check),
                          label: Text(app.l("I'll do it", 'मैं करूँगा/करूँगी', 'मी करेन')),
                        ),
                      if (m.canSendPhoto) ...[
                        if (!kIsWeb)
                          FilledButton.icon(
                            key: const Key('take-photo'),
                            onPressed: _busy ? null : () => _sendPhoto(ImageSource.camera),
                            icon: const Icon(Icons.photo_camera_outlined),
                            label: Text(app.l('Take the photo', 'फ़ोटो लें', 'फोटो काढा')),
                          ),
                        const SizedBox(height: 8),
                        OutlinedButton.icon(
                          key: const Key('pick-photo'),
                          onPressed: _busy ? null : () => _sendPhoto(ImageSource.gallery),
                          icon: const Icon(Icons.photo_library_outlined),
                          label: Text(app.l('Choose a photo', 'फ़ोटो चुनें', 'फोटो निवडा')),
                        ),
                      ],
                      if (m.status == 'submitted')
                        Text(
                          app.l(
                            'Your mentor will look at the photo and sign it.',
                            'मेंटर फ़ोटो देखकर इसे मानेंगे।',
                            'मार्गदर्शक फोटो पाहून ते मान्य करतील.',
                          ),
                          style: K.body,
                        ),
                      if (m.status == 'approved')
                        Text(
                          app.l(
                            'Signed! It is on your Kaabil Card as a Proof of Skill: ${m.skill}.',
                            'मान लिया गया! यह आपके काबिल कार्ड पर हुनर के सबूत के रूप में है: ${m.skill}।',
                            'मान्य झाले! हे तुमच्या काबिल कार्डवर कौशल्याचा पुरावा म्हणून आहे: ${m.skill}.',
                          ),
                          style: const TextStyle(fontSize: 15, color: K.greenInk, fontWeight: FontWeight.w600),
                        ),
                      if (_busy)
                        const Padding(
                          padding: EdgeInsets.all(16),
                          child: Center(child: CircularProgressIndicator()),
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

/// Where the mission's CSR money goes.
class _PaySplit extends StatelessWidget {
  const _PaySplit({required this.pay, required this.fundedBy});

  final MissionPayData pay;
  final String fundedBy;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    Widget part(String label, int rupees, Color tint, Color ink) => Expanded(
      flex: rupees,
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 6),
        color: tint,
        child: Column(
          children: [
            Text(
              '₹$rupees',
              style: TextStyle(fontWeight: FontWeight.w800, color: ink),
            ),
            Text(
              label,
              style: TextStyle(fontSize: 11.5, color: ink),
              textAlign: TextAlign.center,
              maxLines: 1,
            ),
          ],
        ),
      ),
    );
    return Container(
      key: const Key('pay-split'),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: K.surface,
        border: Border.all(color: K.line),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            app.l(
              '₹${pay.total} for this mission, from $fundedBy',
              'इस काम के ₹${pay.total}, $fundedBy से',
              'या कामाचे ₹${pay.total}, $fundedBy कडून',
            ),
            style: const TextStyle(fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 8),
          ClipRRect(
            borderRadius: BorderRadius.circular(12),
            child: Row(
              children: [
                part(app.l('you', 'आपको', 'तुम्हाला'), pay.student, K.greenTint, K.greenInk),
                part(app.l('mentor', 'मेंटर', 'मार्गदर्शक'), pay.mentor, K.amberTint, K.amberInk),
                part('Kaabil', pay.kaabil, K.blueTint, K.blue),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

// ---------------------------------------------------------------- mentor

/// One mission photo the mentor signs: the photo, the Proof Checker's advice, Approve or Ask again.
class MissionSignScreen extends StatefulWidget {
  const MissionSignScreen({super.key, required this.item});

  final MissionReviewData item;

  @override
  State<MissionSignScreen> createState() => _MissionSignScreenState();
}

class _MissionSignScreenState extends State<MissionSignScreen> {
  Future<List<int>>? _photo;
  bool _busy = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _photo ??= context.profileState.api.missionPhoto(widget.item.taskId);
  }

  Future<void> _decide(bool approve) async {
    final app = context.profileState;
    String? note;
    if (!approve) {
      note = await showDialog<String>(context: context, builder: (_) => const _RedoDialog());
      if (note == null) return;
    }
    setState(() => _busy = true);
    try {
      await app.decideMission(widget.item.taskId, approve: approve, note: note);
      if (!mounted) return;
      _say(
        context,
        approve
            ? app.l(
                'Signed. The student gets the Proof of Skill and ₹${widget.item.pay.student}; you get ₹${widget.item.pay.mentor}.',
                'मान लिया। छात्र को हुनर का सबूत और ₹${widget.item.pay.student} मिलेंगे; आपको ₹${widget.item.pay.mentor}।',
                'मान्य केले. विद्यार्थ्याला कौशल्याचा पुरावा आणि ₹${widget.item.pay.student}; तुम्हाला ₹${widget.item.pay.mentor}.',
              )
            : app.l('Sent back with your note.', 'आपके नोट के साथ वापस भेजा।', 'तुमच्या नोंदीसह परत पाठवले.'),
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
    final item = widget.item;
    final c = item.check;
    String verdict(String v) => switch (v) {
      'met' => app.l('Yes', 'हाँ', 'हो'),
      'not_met' => app.l('No', 'नहीं', 'नाही'),
      _ => app.l('Not sure', 'पक्का नहीं', 'खात्री नाही'),
    };
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: ListView(
              padding: const EdgeInsets.only(bottom: 24),
              children: [
                const ScreenHeader(en: 'Mission to sign', hi: 'काम जाँचें', mr: 'काम तपासा'),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text([item.studentName, if (item.cohortName.isNotEmpty) item.cohortName].join(' · '), style: K.small),
                      Text(item.title, style: K.display(22)),
                      const SizedBox(height: 4),
                      Text(
                        '${app.l('The photo should show', 'फ़ोटो में दिखना चाहिए', 'फोटोमध्ये दिसले पाहिजे')}: ${item.photoShows}',
                        style: K.small,
                      ),
                      const SizedBox(height: 12),
                      ClipRRect(
                        borderRadius: BorderRadius.circular(16),
                        child: FutureBuilder<List<int>>(
                          future: _photo,
                          builder: (context, snap) {
                            if (snap.hasData) {
                              return Image.memory(
                                Uint8List.fromList(snap.data!),
                                key: const Key('mission-photo'),
                                fit: BoxFit.cover,
                              );
                            }
                            return Container(
                              height: 220,
                              color: K.greyTint,
                              alignment: Alignment.center,
                              child: snap.hasError
                                  ? Text(app.l('Photo not available', 'फ़ोटो नहीं मिली', 'फोटो मिळाला नाही'))
                                  : const CircularProgressIndicator(),
                            );
                          },
                        ),
                      ),
                      const SizedBox(height: 12),
                      _Summary(check: c),
                      const SizedBox(height: 6),
                      if (item.flags.isEmpty)
                        _Line(
                          Icons.check_circle_outline,
                          K.green,
                          app.l('Nothing unusual found', 'कुछ अजीब नहीं मिला', 'काही वेगळे आढळले नाही'),
                        )
                      else
                        for (final f in item.flags) _Line(Icons.warning_amber_rounded, K.amber, f),
                      const SizedBox(height: 8),
                      Container(
                        key: const Key('proof-checks'),
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: K.surface,
                          border: Border.all(color: K.line),
                          borderRadius: BorderRadius.circular(20),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              app.l(
                                'Proof Checker (advice only)',
                                'प्रूफ़ चेकर (सिर्फ़ सलाह)',
                                'प्रूफ चेकर (फक्त सल्ला)',
                              ),
                              style: const TextStyle(fontWeight: FontWeight.w700),
                            ),
                            const SizedBox(height: 6),
                            Text(
                              '${app.l('Shows the task?', 'काम दिखता है?', 'काम दिसते?')} '
                              '${c.aiChecked ? verdict(c.showsTask) : app.l('AI not available', 'AI उपलब्ध नहीं', 'AI उपलब्ध नाही')}',
                            ),
                            if (c.whatItShows.isNotEmpty) Text('“${c.whatItShows}”', style: K.small),
                            Text(
                              '${app.l('Taken after the mission started?', 'काम शुरू होने के बाद ली गई?', 'काम सुरू झाल्यानंतर काढला?')} ${verdict(c.time)}',
                            ),
                            Text(_placeLine(app, c), key: const Key('proof-place')),
                            Text(
                              c.gps == 'present' && c.lat != null
                                  ? '${app.l('Location', 'जगह', 'ठिकाण')}: ${c.lat!.toStringAsFixed(4)}, ${c.lng!.toStringAsFixed(4)}'
                                  : app.l('No location in the photo', 'फ़ोटो में जगह नहीं', 'फोटोमध्ये ठिकाण नाही'),
                              style: K.small,
                            ),
                            if (item.attempts > 1)
                              Text(
                                app.l(
                                  'Attempt ${item.attempts}',
                                  'प्रयास ${item.attempts}',
                                  'प्रयत्न ${item.attempts}',
                                ),
                                style: K.small,
                              ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 10),
                      _AiPanel(check: c),
                      const SizedBox(height: 16),
                      FilledButton.icon(
                        key: const Key('approve-mission'),
                        onPressed: _busy ? null : () => _decide(true),
                        icon: const Icon(Icons.verified),
                        label: Text(app.l('Approve and sign', 'मानें और साइन करें', 'मान्य करा आणि सही करा')),
                      ),
                      const SizedBox(height: 8),
                      OutlinedButton.icon(
                        key: const Key('redo-mission'),
                        onPressed: _busy ? null : () => _decide(false),
                        icon: const Icon(Icons.replay),
                        label: Text(app.l('Ask for a new photo', 'नई फ़ोटो माँगें', 'नवीन फोटो मागा')),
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

/// Made by AI? What the photo's own metadata says and what the vision model sees. A hint, not proof.
class _AiPanel extends StatelessWidget {
  const _AiPanel({required this.check});

  final ProofCheckData check;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final c = check;
    final (icon, tint, ink, label) = switch (c.aiGenerated) {
      'likely' => (
        Icons.smart_toy_outlined,
        const Color(0xFFFDE4E1),
        K.red,
        app.l('Likely made by AI', 'शायद AI से बनी', 'बहुधा AI ने बनवलेला'),
      ),
      'possible' => (
        Icons.help_outline,
        K.amberTint,
        K.amberInk,
        app.l('Maybe made by AI', 'हो सकता है AI से बनी हो', 'कदाचित AI ने बनवलेला'),
      ),
      _ => (
        Icons.photo_camera_outlined,
        K.greenTint,
        K.greenInk,
        app.l('No signs of AI found', 'AI के कोई संकेत नहीं मिले', 'AI ची कोणतीही चिन्हे आढळली नाहीत'),
      ),
    };
    String lookAnswer() => switch (c.looksAiMade) {
      'yes' => app.l('Yes', 'हाँ', 'हो'),
      'no' => app.l('No', 'नहीं', 'नाही'),
      _ => app.l('Not sure', 'पक्का नहीं', 'खात्री नाही'),
    };
    return Container(
      key: Key('ai-verdict-${c.aiGenerated}'),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(color: tint, borderRadius: BorderRadius.circular(20)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, color: ink),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  label,
                  style: TextStyle(fontWeight: FontWeight.w800, color: ink),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          if (c.aiTool != null)
            Text(
              '${app.l('The photo file says it was made by', 'फ़ोटो फ़ाइल के अनुसार इसे बनाया', 'फोटो फाइलनुसार हे बनवले')}: ${c.aiTool}',
            ),
          Text(
            '${app.l('Camera', 'कैमरा', 'कॅमेरा')}: '
            '${c.camera ?? app.l('not in the photo', 'फ़ोटो में नहीं', 'फोटोमध्ये नाही')}',
          ),
          if (c.software != null) Text('${app.l('Software', 'सॉफ़्टवेयर', 'सॉफ्टवेअर')}: ${c.software}'),
          if (c.contentCredentials)
            Text(
              app.l(
                'Has Content Credentials (C2PA): check them with a verify tool',
                'इसमें Content Credentials (C2PA) हैं',
                'यात Content Credentials (C2PA) आहेत',
              ),
            ),
          if (c.looksAiMade != 'not_sure' || c.aiClues.isNotEmpty)
            Text(
              '${app.l('Looks AI-made to the AI?', 'AI को AI से बनी लगती है?', 'AI ला AI ने बनवलेला वाटतो?')} '
              '${lookAnswer()}${c.aiClues.isEmpty ? '' : ' (${c.aiClues})'}',
            ),
          const SizedBox(height: 4),
          Text(
            app.l(
              'A hint, not proof: forwarded photos lose these details, and no AI check is always right.',
              'यह सिर्फ़ संकेत है, सबूत नहीं: फ़ॉरवर्ड की गई फ़ोटो में ये जानकारी नहीं रहती, और कोई AI जाँच हमेशा सही नहीं होती।',
              'हा फक्त संकेत आहे, पुरावा नाही: फॉरवर्ड केलेल्या फोटोमध्ये ही माहिती राहत नाही, आणि कोणतीही AI तपासणी नेहमी बरोबर नसते.',
            ),
            style: K.small,
          ),
        ],
      ),
    );
  }
}

/// Metres as "12 m" or "2.3 km".
String _distance(int metres) => metres < 1000 ? '$metres m' : '${(metres / 1000).toStringAsFixed(1)} km';

/// Was it taken at the mission's place? From the photo's own GPS, or the phone's when sending.
String _placeLine(ProfileState app, ProofCheckData c) {
  final village = c.siteVillage;
  final distance = c.siteDistanceM;
  final byPhone = c.placeFrom == 'phone' ? app.l(' (phone location)', ' (फ़ोन की जगह)', ' (फोनचे ठिकाण)') : '';
  if (village == null || distance == null) {
    return c.placeFrom == null
        ? app.l('Place: no location to check', 'जगह: जाँचने को कोई जगह नहीं', 'ठिकाण: तपासायला ठिकाण नाही')
        : app.l('Place: not set for this mission yet', 'जगह: इस काम के लिए अभी तय नहीं',
            'ठिकाण: या कामासाठी अजून ठरलेले नाही');
  }
  final far = _distance(distance);
  final within = _distance(c.siteRadiusM ?? 0);
  if (c.place == 'met') {
    return c.siteApproximate
        ? app.l('Place: in $village$byPhone', 'जगह: $village में$byPhone', 'ठिकाण: $village मध्ये$byPhone')
        : app.l('Place: at $village, $far away (within $within)$byPhone',
            'जगह: $village पर, $far दूर ($within के अंदर)$byPhone',
            'ठिकाण: $village येथे, $far दूर ($within च्या आत)$byPhone');
  }
  return app.l('Place: $far from $village (should be within $within)$byPhone',
      'जगह: $village से $far दूर ($within के अंदर होनी चाहिए)$byPhone',
      'ठिकाण: $village पासून $far दूर ($within च्या आत हवे)$byPhone');
}

/// The Proof Checker's one line: "Looks fine" or "Look closely: N things to check". Advice only.
class _Summary extends StatelessWidget {
  const _Summary({required this.check});

  final ProofCheckData check;

  @override
  Widget build(BuildContext context) {
    final fine = check.look == 'fine';
    final color = fine ? K.green : K.amber;
    return Container(
      key: const Key('proof-summary'),
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(14),
      ),
      child: Row(
        children: [
          Icon(fine ? Icons.check_circle : Icons.error_outline, color: color),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              check.summary.isEmpty ? (fine ? 'Looks fine' : 'Look closely') : check.summary,
              style: const TextStyle(fontWeight: FontWeight.w700),
            ),
          ),
        ],
      ),
    );
  }
}

class _Line extends StatelessWidget {
  const _Line(this.icon, this.color, this.text);

  final IconData icon;
  final Color color;
  final String text;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 6),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 18, color: color),
        const SizedBox(width: 8),
        Expanded(child: Text(text, style: K.body)),
      ],
    ),
  );
}

class _RedoDialog extends StatefulWidget {
  const _RedoDialog();

  @override
  State<_RedoDialog> createState() => _RedoDialogState();
}

class _RedoDialogState extends State<_RedoDialog> {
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
      title: Text(app.l('What should the new photo show?', 'नई फ़ोटो में क्या दिखे?', 'नवीन फोटोमध्ये काय दिसावे?')),
      content: TextField(
        key: const Key('redo-note'),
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
            key: const Key('send-redo'),
            onPressed: value.text.trim().isEmpty ? null : () => Navigator.of(context).pop(value.text.trim()),
            child: Text(app.l('Send', 'भेजें', 'पाठवा')),
          ),
        ),
      ],
    );
  }
}

/// A Proof of Skill line, for the Kaabil Card.
class SkillProofTile extends StatelessWidget {
  const SkillProofTile({super.key, required this.proof});

  final SkillProofData proof;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final on = proof.verifiedOn;
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(
        children: [
          const Icon(Icons.workspace_premium, color: K.saffron),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(proof.skill, style: const TextStyle(fontWeight: FontWeight.w700)),
                Text(
                  '${proof.title}${on == null ? '' : ' · ${app.l('signed', 'साइन', 'सही')} ${on.day}/${on.month}/${on.year}'}',
                  style: K.small,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
