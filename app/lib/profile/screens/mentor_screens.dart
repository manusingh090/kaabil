// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'dart:async';

// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../app/theme.dart';
import '../../platform/voice/voice.dart';
import '../app.dart';
import '../reply_player.dart';
import '../ui.dart';
import 'alerts_screen.dart';
import 'know_me_screen.dart' show Recorder;
import 'mission_screens.dart' show MissionSignScreen;
import 'module_screens.dart';

/// "14:05" today, "27 Nov 14:05" on another day, in the phone's own time.
String _time(DateTime at) {
  final t = at.toLocal();
  final now = DateTime.now();
  String two(int n) => n.toString().padLeft(2, '0');
  final clock = '${two(t.hour)}:${two(t.minute)}';
  if (t.year == now.year && t.month == now.month && t.day == now.day) return clock;
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  return '${t.day} ${months[t.month - 1]} $clock';
}

void _push(BuildContext context, Widget screen) =>
    Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => screen));

/// Opens the phone's dialer. Demo build, open by design: mentors and cohort members see each other's
/// numbers so they can call.
Future<void> callNumber(String phone) => launchUrl(Uri(scheme: 'tel', path: phone));

class _CallButton extends StatelessWidget {
  const _CallButton({required this.phone});

  final String? phone;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final number = phone;
    if (number == null || number.isEmpty) return const SizedBox.shrink();
    return OutlinedButton.icon(
      key: Key('call-$number'),
      icon: const Icon(Icons.call, color: K.green),
      label: Text('${app.l('Call', 'कॉल', 'कॉल')} $number'),
      onPressed: () => callNumber(number),
    );
  }
}

Widget _section(String text) => Padding(
  padding: const EdgeInsets.fromLTRB(20, 18, 20, 8),
  child: Text(text, style: K.display(18)),
);

// ---------------------------------------------------------------- student: groups and chats

/// Students: their groups and chats, and cohorts Kaabil suggests (with why).
class MentorsScreen extends StatefulWidget {
  const MentorsScreen({super.key});

  @override
  State<MentorsScreen> createState() => _MentorsScreenState();
}

class _MentorsScreenState extends State<MentorsScreen> {
  List<ConversationData>? _chats;
  List<CohortData>? _suggested;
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
      final results = await Future.wait([
        app.api.conversations(lang: app.lang),
        app.api.findCohorts(lat: app.locationAllowed ? app.lastSpot?.lat : null, lon: app.locationAllowed ? app.lastSpot?.lon : null, lang: app.lang),
      ]);
      if (!mounted) return;
      setState(() {
        _chats = results[0] as List<ConversationData>;
        _suggested = results[1] as List<CohortData>;
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final chats = _chats;
    final suggested = _suggested;
    return Scaffold(
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: _load,
          child: ListView(
            padding: const EdgeInsets.only(bottom: 24),
            children: [
              ScreenHeader(
                en: 'Mentors',
                hi: 'मेंटर',
                mr: 'मार्गदर्शक',
                below: Text(
                  app.l(
                    'Join a group of students on your path. Your mentor guides you, by chat or a call.',
                    'अपने रास्ते के छात्रों के ग्रुप से जुड़ें। मेंटर चैट या कॉल पर मदद करेंगे।',
                    'तुमच्या मार्गावरील विद्यार्थ्यांच्या गटात सामील व्हा. मार्गदर्शक चॅट किंवा कॉलवर मदत करतील.',
                  ),
                  style: K.small,
                ),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 4),
                child: HomeTile(
                  key: const Key('modules'),
                  icon: Icons.menu_book_outlined,
                  tint: K.blueTint,
                  ink: K.blue,
                  title: app.l('Learn from mentors', 'मेंटर से सीखें', 'मार्गदर्शकांकडून शिका'),
                  subtitle: app.l(
                    'Short courses by mentors, some free',
                    'मेंटर के छोटे कोर्स, कुछ मुफ़्त',
                    'मार्गदर्शकांचे छोटे कोर्स, काही मोफत',
                  ),
                  onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const ModulesScreen())),
                ),
              ),
              if (_error != null) Padding(padding: const EdgeInsets.all(20), child: Text(_error!, style: const TextStyle(color: K.red))),
              if (chats == null || suggested == null)
                const Padding(padding: EdgeInsets.all(40), child: Center(child: CircularProgressIndicator()))
              else ...[
                if (chats.isNotEmpty) ...[
                  _section(app.l('My groups and chats', 'मेरे ग्रुप और चैट', 'माझे गट आणि चॅट')),
                  for (final c in chats) _ConversationTile(conversation: c, onBack: _load),
                ],
                _section(app.l('Groups that fit you', 'आपके लिए ग्रुप', 'तुमच्यासाठी गट')),
                if (suggested.isEmpty)
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 20),
                    child: Text(app.l('No groups yet.', 'अभी कोई ग्रुप नहीं।', 'अजून गट नाहीत.'), style: K.small),
                  ),
                for (final c in suggested) _CohortTile(cohort: c, onBack: _load),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _ConversationTile extends StatelessWidget {
  const _ConversationTile({required this.conversation, required this.onBack});

  final ConversationData conversation;
  final Future<void> Function() onBack;

  @override
  Widget build(BuildContext context) {
    final c = conversation;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
      child: Material(
        key: Key('chat-${c.id}'),
        color: K.surface,
        borderRadius: BorderRadius.circular(16),
        child: ListTile(
          leading: CircleAvatar(
            backgroundColor: c.kind == 'group' ? K.peach : K.greenTint,
            child: Icon(c.kind == 'group' ? Icons.groups : Icons.person, color: c.kind == 'group' ? K.peachInk : K.green),
          ),
          title: Text(c.title, style: const TextStyle(fontWeight: FontWeight.w700)),
          subtitle: Text(c.lastText ?? '', maxLines: 1, overflow: TextOverflow.ellipsis),
          trailing: c.unread > 0
              ? CircleAvatar(radius: 12, backgroundColor: K.saffron, child: Text('${c.unread}', style: const TextStyle(fontSize: 12, color: K.ink)))
              : null,
          onTap: () async {
            await Navigator.of(context).push(
              MaterialPageRoute<void>(builder: (_) => ChatScreen(conversationId: c.id, title: c.title)),
            );
            await onBack();
          },
        ),
      ),
    );
  }
}

class _CohortTile extends StatelessWidget {
  const _CohortTile({required this.cohort, required this.onBack});

  final CohortData cohort;
  final Future<void> Function() onBack;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final c = cohort;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
      child: Material(
        key: Key('cohort-${c.id}'),
        color: K.surface,
        borderRadius: BorderRadius.circular(18),
        child: InkWell(
          borderRadius: BorderRadius.circular(18),
          onTap: () async {
            await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => CohortScreen(cohortId: c.id)));
            await onBack();
          },
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(child: Text(c.name, style: K.display(17, height: 1.2))),
                    if (c.joined) Tag(app.l('Joined', 'जुड़े हुए', 'सामील'), blue: true),
                    if (c.myStatus == 'requested') Tag(app.l('Asked', 'अनुरोध भेजा', 'विनंती पाठवली')),
                  ],
                ),
                const SizedBox(height: 2),
                Text('${c.mentor.name} · ${c.mentor.organisation?.name ?? ''}', style: K.small),
                Text('${c.membersCount} ${app.l('students', 'छात्र', 'विद्यार्थी')}${c.district == null ? '' : ' · ${c.district}'}', style: K.small),
                if (c.why.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  Text(app.l('Why Kaabil suggests it', 'काबिल ने क्यों सुझाया', 'काबिलने का सुचवले'), style: K.tiny),
                  const SizedBox(height: 4),
                  Wrap(spacing: 6, runSpacing: 6, children: [for (final w in c.why) Tag(w)]),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// A cohort: its mentor (with a Call button), the members and their numbers, join, chats. The
/// cohort's mentor also accepts requests, removes members and sets announce-only and the pinned note.
class CohortScreen extends StatefulWidget {
  const CohortScreen({super.key, required this.cohortId});

  final String cohortId;

  @override
  State<CohortScreen> createState() => _CohortScreenState();
}

class _CohortScreenState extends State<CohortScreen> {
  CohortData? _cohort;
  bool _busy = false;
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
      final c = await app.api.cohort(widget.cohortId, lang: app.lang);
      if (mounted) setState(() => _cohort = c);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _run(Future<CohortData> Function() action) async {
    setState(() => _busy = true);
    try {
      final c = await action();
      if (mounted) setState(() => _cohort = c);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _pin(CohortData c) async {
    final app = context.profileState;
    final text = TextEditingController(text: c.pinned ?? '');
    final value = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(app.l('Pinned note', 'पिन किया संदेश', 'पिन केलेला संदेश')),
        content: TextField(key: const Key('pin-input'), controller: text, maxLines: 3),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: Text(app.l('Cancel', 'रद्द', 'रद्द'))),
          FilledButton(key: const Key('pin-save'), onPressed: () => Navigator.pop(ctx, text.text), child: Text(app.l('Save', 'सेव', 'सेव्ह'))),
        ],
      ),
    );
    if (value != null) await _run(() => app.api.updateCohort(c.id, pinned: value));
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final c = _cohort;
    final mine = c != null && app.me?.id == c.mentor.id;
    return Scaffold(
      body: SafeArea(
        child: c == null
            ? Center(child: _error != null ? Text(_error!) : const CircularProgressIndicator())
            : ListView(
                padding: const EdgeInsets.only(bottom: 24),
                children: [
                  ScreenHeader(en: c.name, hi: c.name, mr: c.name, below: Text(c.about, style: K.small)),
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 20),
                    child: Card(
                      child: Padding(
                        padding: const EdgeInsets.all(14),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Text(app.l('Mentor', 'मेंटर', 'मार्गदर्शक'), style: K.tiny),
                            Text(c.mentor.name, style: K.display(18)),
                            Text(c.mentor.title, style: K.small),
                            if (c.mentor.organisation != null) Text(c.mentor.organisation!.name, style: K.small),
                            const SizedBox(height: 8),
                            if (!mine) _CallButton(phone: c.mentor.phone),
                            if (!mine)
                              TextButton.icon(
                                key: const Key('open-mentor'),
                                icon: const Icon(Icons.info_outline),
                                label: Text(app.l('About this mentor', 'मेंटर के बारे में', 'मार्गदर्शकाबद्दल')),
                                onPressed: () => _push(context, MentorScreen(mentorId: c.mentor.id)),
                              ),
                          ],
                        ),
                      ),
                    ),
                  ),
                  if (c.pinned != null)
                    Padding(
                      padding: const EdgeInsets.fromLTRB(20, 10, 20, 0),
                      child: Container(
                        key: const Key('pinned'),
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(color: K.amberTint, borderRadius: BorderRadius.circular(14)),
                        child: Row(children: [const Icon(Icons.push_pin, color: K.amber), const SizedBox(width: 8), Expanded(child: Text(c.pinned!))]),
                      ),
                    ),
                  Padding(
                    padding: const EdgeInsets.fromLTRB(20, 12, 20, 0),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        if (!mine && c.myStatus == null || c.myStatus == 'left')
                          FilledButton.icon(
                            key: const Key('join-cohort'),
                            icon: const Icon(Icons.group_add),
                            label: Text(c.open ? app.l('Join this group', 'ग्रुप से जुड़ें', 'गटात सामील व्हा') : app.l('Ask to join', 'जुड़ने का अनुरोध', 'सामील होण्याची विनंती')),
                            onPressed: _busy ? null : () => _run(() => app.api.joinCohort(c.id, lang: app.lang)),
                          ),
                        if (c.myStatus == 'requested')
                          Text(app.l('Waiting for the mentor to accept you.', 'मेंटर की मंज़ूरी का इंतज़ार।', 'मार्गदर्शकाच्या मंजुरीची वाट.'), style: K.small),
                        if (c.joined || mine)
                          FilledButton.icon(
                            key: const Key('open-group-chat'),
                            icon: const Icon(Icons.forum),
                            label: Text(app.l('Group chat', 'ग्रुप चैट', 'गट चॅट')),
                            onPressed: () => _push(context, ChatScreen(conversationId: c.conversationId, title: c.name)),
                          ),
                        if (c.joined && !mine) ...[
                          const SizedBox(height: 8),
                          OutlinedButton.icon(
                            key: const Key('message-mentor'),
                            icon: const Icon(Icons.chat_bubble_outline),
                            label: Text(app.l('Message the mentor', 'मेंटर को संदेश', 'मार्गदर्शकाला संदेश')),
                            onPressed: () async {
                              final chat = await app.api.directChat(c.mentor.id);
                              if (context.mounted) _push(context, ChatScreen(conversationId: chat.id, title: chat.title));
                            },
                          ),
                          TextButton(
                            key: const Key('leave-cohort'),
                            onPressed: _busy ? null : () => _run(() => app.api.leaveCohort(c.id, lang: app.lang)),
                            child: Text(app.l('Leave the group', 'ग्रुप छोड़ें', 'गट सोडा')),
                          ),
                        ],
                        if (mine) ...[
                          SwitchListTile(
                            key: const Key('announce-only'),
                            title: Text(app.l('Only I post in the group', 'ग्रुप में सिर्फ़ मैं लिखूँ', 'गटात फक्त मी लिहीन')),
                            value: c.announceOnly,
                            onChanged: _busy ? null : (v) => _run(() => app.api.updateCohort(c.id, announceOnly: v)),
                          ),
                          OutlinedButton.icon(
                            key: const Key('edit-pin'),
                            icon: const Icon(Icons.push_pin_outlined),
                            label: Text(app.l('Pin a note', 'संदेश पिन करें', 'संदेश पिन करा')),
                            onPressed: () => _pin(c),
                          ),
                        ],
                      ],
                    ),
                  ),
                  _section('${app.l('Members', 'सदस्य', 'सदस्य')} (${c.membersCount})'),
                  for (final m in c.members)
                    Padding(
                      padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                      child: Material(
                        key: Key('member-${m.person.id}'),
                        color: K.surface,
                        borderRadius: BorderRadius.circular(14),
                        child: ListTile(
                          leading: const CircleAvatar(backgroundColor: K.blueTint, child: Icon(Icons.person, color: K.blue)),
                          title: Text(m.person.name, style: const TextStyle(fontWeight: FontWeight.w700)),
                          subtitle: Text(
                            [m.person.studies, m.person.place, if (m.person.phone != null) m.person.phone, if (m.status == 'requested') app.l('wants to join', 'जुड़ना चाहते हैं', 'सामील होऊ इच्छितात')]
                                .whereType<String>()
                                .join(' · '),
                          ),
                          trailing: Wrap(
                            spacing: 4,
                            children: [
                              if (m.person.phone != null)
                                IconButton(
                                  tooltip: app.l('Call', 'कॉल', 'कॉल'),
                                  icon: const Icon(Icons.call, color: K.green),
                                  onPressed: () => callNumber(m.person.phone!),
                                ),
                              if (mine && m.status == 'requested')
                                IconButton(
                                  key: Key('accept-${m.person.id}'),
                                  tooltip: app.l('Accept', 'स्वीकारें', 'स्वीकारा'),
                                  icon: const Icon(Icons.check_circle, color: K.green),
                                  onPressed: () => _run(() => app.api.decideMember(c.id, m.person.id, 'accept')),
                                ),
                            ],
                          ),
                          onTap: mine ? () => _push(context, StudentPageScreen(studentId: m.person.id)) : null,
                        ),
                      ),
                    ),
                ],
              ),
      ),
    );
  }
}

/// A mentor's page: organisation, paths, languages, what they help with, number and cohorts.
class MentorScreen extends StatefulWidget {
  const MentorScreen({super.key, required this.mentorId});

  final String mentorId;

  @override
  State<MentorScreen> createState() => _MentorScreenState();
}

class _MentorScreenState extends State<MentorScreen> {
  late final Future<MentorData> _mentor = context.profileState.api.mentor(widget.mentorId, lang: context.profileState.lang);

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Scaffold(
      body: SafeArea(
        child: FutureBuilder<MentorData>(
          future: _mentor,
          builder: (context, snap) {
            final m = snap.data;
            if (snap.hasError) return Center(child: Text('${snap.error}'));
            if (m == null) return const Center(child: CircularProgressIndicator());
            return ListView(
              padding: const EdgeInsets.only(bottom: 24),
              children: [
                ScreenHeader(en: m.brief.name, hi: m.brief.name, mr: m.brief.name, below: Text(m.brief.title, style: K.small)),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      if (m.brief.organisation != null) Text(m.brief.organisation!.name, style: K.body),
                      if (m.district != null) Text(m.district!, style: K.small),
                      const SizedBox(height: 10),
                      _CallButton(phone: m.brief.phone),
                      const SizedBox(height: 12),
                      Text(app.l('Helps with', 'किसमें मदद', 'कशात मदत'), style: K.tiny),
                      Text(m.helpOffered, style: K.body),
                      const SizedBox(height: 12),
                      Wrap(spacing: 6, runSpacing: 6, children: [for (final t in m.careerTitles) Tag(t, blue: true)]),
                    ],
                  ),
                ),
                _section(app.l('Groups', 'ग्रुप', 'गट')),
                for (final c in m.cohorts) _CohortTile(cohort: c, onBack: () async {}),
              ],
            );
          },
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------- chat (group or one-to-one)

/// A group or one-to-one chat. Messages come in the reader's language (translated once on the server);
/// "original" shows what was written or said. Voice notes are recorded with the mic and played back.
/// The chat is polled every few seconds while it is open (no push).
class ChatScreen extends StatefulWidget {
  const ChatScreen({
    super.key,
    required this.conversationId,
    required this.title,
    this.recorder,
    this.player,
    this.pollEvery = const Duration(seconds: 4),
  });

  final String conversationId;
  final String title;
  final Recorder? recorder;
  final ReplyPlayer? player;
  final Duration pollEvery;

  @override
  State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> {
  final _text = TextEditingController();
  final _scroll = ScrollController();
  late final VoiceRecorder? _voice = widget.recorder == null ? VoiceRecorder() : null;
  late final ReplyPlayer _player = widget.player ?? ReplyPlayer();
  final List<ChatMessageData> _messages = [];
  final Set<String> _showOriginal = {};
  ConversationData? _conversation;
  String? _after;
  Timer? _poll;
  bool _recording = false;
  bool _sending = false;
  String? _error;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_poll != null) return;
    _fetch();
    _poll = Timer.periodic(widget.pollEvery, (_) => _fetch());
  }

  @override
  void dispose() {
    _poll?.cancel();
    _text.dispose();
    _scroll.dispose();
    if (widget.player == null) _player.dispose();
    _voice?.dispose();
    super.dispose();
  }

  Future<void> _fetch() async {
    final app = context.profileState;
    try {
      final page = await app.api.messages(widget.conversationId, after: _after, lang: app.lang);
      if (!mounted) return;
      setState(() {
        _conversation = page.conversation;
        final known = _messages.map((m) => m.id).toSet();
        _messages.addAll(page.messages.where((m) => !known.contains(m.id)));
        _after = page.serverTime;
      });
      if (page.messages.isNotEmpty) _toEnd();
    } on ApiException catch (e) {
      if (mounted && _messages.isEmpty) setState(() => _error = e.message);
    }
  }

  void _toEnd() => WidgetsBinding.instance.addPostFrameCallback((_) {
    if (_scroll.hasClients) _scroll.jumpTo(_scroll.position.maxScrollExtent);
  });

  Future<void> _send({List<int>? audio, String filename = 'voice.webm'}) async {
    final app = context.profileState;
    final text = _text.text.trim();
    if (audio == null && text.isEmpty) return;
    setState(() => _sending = true);
    try {
      final sent = await app.api.sendMessage(widget.conversationId, text: audio == null ? text : null, lang: app.lang, audio: audio, filename: filename);
      if (!mounted) return;
      _text.clear();
      setState(() {
        if (!_messages.any((m) => m.id == sent.id)) _messages.add(sent);
      });
      _toEnd();
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  Future<void> _mic() async {
    if (_recording) {
      final audio = await (widget.recorder?.stop ?? _voice!.stop)();
      setState(() => _recording = false);
      if (audio != null) await _send(audio: audio.bytes, filename: 'voice.${audio.ext}');
      return;
    }
    _player.unlock();
    final ok = await (widget.recorder?.start ?? _voice!.start)();
    if (mounted) setState(() => _recording = ok);
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final c = _conversation;
    final canPost = c?.canPost ?? true;
    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            ScreenHeader(
              en: widget.title,
              hi: widget.title,
              mr: widget.title,
              trailing: c?.other?.phone != null
                  ? IconButton(
                      key: const Key('chat-call'),
                      tooltip: '${app.l('Call', 'कॉल', 'कॉल')} ${c!.other!.phone}',
                      icon: const Icon(Icons.call, color: K.green),
                      onPressed: () => callNumber(c.other!.phone!),
                    )
                  : c?.cohortId != null
                  ? IconButton(
                      key: const Key('chat-group-info'),
                      tooltip: app.l('Group members', 'ग्रुप के सदस्य', 'गटातील सदस्य'),
                      icon: const Icon(Icons.groups, color: K.blue),
                      onPressed: () => _push(context, CohortScreen(cohortId: c!.cohortId!)),
                    )
                  : null,
              below: c == null
                  ? null
                  : Text(
                      c.kind == 'group'
                          ? '${c.membersCount} ${app.l('people', 'लोग', 'लोक')}'
                          : [c.other?.studies, c.other?.place, c.other?.phone].whereType<String>().join(' · '),
                      style: K.small,
                    ),
            ),
            if (c?.pinned != null)
              Container(
                key: const Key('chat-pinned'),
                margin: const EdgeInsets.symmetric(horizontal: 16),
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(color: K.amberTint, borderRadius: BorderRadius.circular(12)),
                child: Row(children: [const Icon(Icons.push_pin, color: K.amber, size: 18), const SizedBox(width: 6), Expanded(child: Text(c!.pinned!))]),
              ),
            Expanded(
              child: _error != null
                  ? Center(child: Text(_error!))
                  : c != null && _messages.isEmpty
                  ? Center(
                      child: Padding(
                        padding: const EdgeInsets.all(24),
                        child: Text(
                          c.kind == 'group'
                              ? app.l(
                                  'No messages yet. Say namaste to your group!',
                                  'अभी कोई संदेश नहीं। अपने ग्रुप को नमस्ते कहिए!',
                                  'अजून संदेश नाहीत. तुमच्या गटाला नमस्कार म्हणा!',
                                )
                              : app.l(
                                  'No messages yet. Ask your first question.',
                                  'अभी कोई संदेश नहीं। अपना पहला सवाल पूछिए।',
                                  'अजून संदेश नाहीत. तुमचा पहिला प्रश्न विचारा.',
                                ),
                          key: const Key('chat-empty'),
                          textAlign: TextAlign.center,
                          style: K.small,
                        ),
                      ),
                    )
                  : ListView.builder(
                      key: const Key('messages'),
                      controller: _scroll,
                      padding: const EdgeInsets.all(16),
                      itemCount: _messages.length,
                      itemBuilder: (_, i) => _Bubble(
                        message: _messages[i],
                        original: _showOriginal.contains(_messages[i].id),
                        onToggle: () => setState(() {
                          final id = _messages[i].id;
                          _showOriginal.contains(id) ? _showOriginal.remove(id) : _showOriginal.add(id);
                        }),
                        onPlay: () {
                          _player.unlock();
                          _player.play(app.api.voiceNoteUrl(widget.conversationId, _messages[i].id).toString());
                        },
                      ),
                    ),
            ),
            if (!canPost)
              Padding(
                padding: const EdgeInsets.all(16),
                child: Text(
                  app.l('Only the mentor posts in this group.', 'इस ग्रुप में सिर्फ़ मेंटर लिखते हैं।', 'या गटात फक्त मार्गदर्शक लिहितात.'),
                  key: const Key('announce-only-note'),
                  style: K.small,
                ),
              )
            else
              Padding(
                padding: const EdgeInsets.fromLTRB(12, 4, 12, 12),
                child: Row(
                  children: [
                    MicButton(
                      key: const Key('chat-mic'),
                      size: 52,
                      recording: _recording,
                      tooltip: app.l('Record a voice note', 'आवाज़ संदेश', 'आवाज संदेश'),
                      onPressed: _sending ? null : _mic,
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextField(
                        key: const Key('chat-input'),
                        controller: _text,
                        minLines: 1,
                        maxLines: 4,
                        enabled: !_recording,
                        decoration: InputDecoration(hintText: app.l('Write a message', 'संदेश लिखें', 'संदेश लिहा')),
                        onSubmitted: (_) => _send(),
                      ),
                    ),
                    const SizedBox(width: 6),
                    IconButton.filled(
                      key: const Key('chat-send'),
                      icon: const Icon(Icons.send),
                      onPressed: _sending || _recording ? null : _send,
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

class _Bubble extends StatelessWidget {
  const _Bubble({required this.message, required this.original, required this.onToggle, required this.onPlay});

  final ChatMessageData message;
  final bool original;
  final VoidCallback onToggle;
  final VoidCallback onPlay;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final m = message;
    final mentor = m.senderRole == 'mentor';
    final shown = original ? m.original : m.text;
    return Align(
      alignment: m.mine ? Alignment.centerRight : Alignment.centerLeft,
      child: Container(
        key: Key('message-${m.id}'),
        constraints: const BoxConstraints(maxWidth: 420),
        margin: const EdgeInsets.only(bottom: 8),
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: m.mine ? K.blue : (mentor ? K.greenTint : K.surface),
          borderRadius: BorderRadius.circular(18),
          border: m.mine ? null : Border.all(color: K.line),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (!m.mine)
              Text(
                mentor ? '${m.senderName} · ${app.l('mentor', 'मेंटर', 'मार्गदर्शक')}' : m.senderName,
                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: mentor ? K.green : K.muted),
              ),
            if (shown.isNotEmpty) Text(shown, style: TextStyle(fontSize: 16, color: m.mine ? K.surface : K.ink)),
            if (m.hasVoice)
              TextButton.icon(
                key: Key('play-${m.id}'),
                icon: Icon(Icons.play_circle, color: m.mine ? K.surface : K.blue),
                label: Text(app.l('Play voice note', 'आवाज़ सुनें', 'आवाज ऐका'), style: TextStyle(color: m.mine ? K.surface : K.blue)),
                onPressed: onPlay,
              ),
            if (!m.mine && m.original.isNotEmpty && m.original != m.text)
              GestureDetector(
                onTap: onToggle,
                child: Text(
                  original ? app.l('Show translation', 'अनुवाद देखें', 'भाषांतर पहा') : app.l('Show original', 'मूल देखें', 'मूळ पहा'),
                  style: const TextStyle(fontSize: 12, color: K.blue, decoration: TextDecoration.underline),
                ),
              ),
            if (!m.translated && m.original.isNotEmpty && !m.mine)
              Text(app.l('Not translated', 'अनुवाद नहीं हुआ', 'भाषांतर झाले नाही'), style: K.tiny),
            Align(
              alignment: Alignment.bottomRight,
              child: Text(
                _time(m.createdAt),
                style: TextStyle(fontSize: 11, color: m.mine ? K.nightLine : K.muted),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------- mentor view

/// Mentors' home: their cohorts (with join requests) and chats.
class MentorHomeScreen extends StatefulWidget {
  const MentorHomeScreen({super.key});

  @override
  State<MentorHomeScreen> createState() => _MentorHomeScreenState();
}

class _MentorHomeScreenState extends State<MentorHomeScreen> {
  List<CohortData>? _cohorts;
  List<ConversationData>? _chats;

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
    app.refreshMentor();
    try {
      final results = await Future.wait([app.api.myCohorts(lang: app.lang), app.api.conversations(lang: app.lang)]);
      if (!mounted) return;
      setState(() {
        _cohorts = results[0] as List<CohortData>;
        _chats = (results[1] as List<ConversationData>).where((c) => c.kind == 'direct').toList();
      });
    } on ApiException {
      if (mounted) {
        setState(() {
          _cohorts = const [];
          _chats = const [];
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final name = app.me?.name ?? '';
    return Scaffold(
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: _load,
          child: ListView(
            padding: const EdgeInsets.only(bottom: 24),
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 20, 20, 0),
                child: Row(
                  children: [
                    Expanded(child: Text('Kaabil', style: K.display(28, color: K.blue, height: 1))),
                    const AlertBell(),
                    const SizedBox(width: 8),
                    LanguageButton(app: app),
                    const SizedBox(width: 8),
                    RoundButton(key: const Key('sign-out'), icon: Icons.logout, tooltip: app.l('Sign out', 'लॉग आउट', 'लॉग आउट'), onPressed: app.signOut),
                  ],
                ),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 12, 20, 0),
                child: Text('${app.l('Namaste', 'नमस्ते', 'नमस्कार')}${name.isEmpty ? '' : ', $name'}', style: K.display(28)),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 2, 20, 0),
                child: Text(app.l('Your groups and students', 'आपके ग्रुप और छात्र', 'तुमचे गट आणि विद्यार्थी'), style: K.small),
              ),
              const SizedBox(height: 14),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 20),
                child: Column(
                  children: [
                    HomeTile(
                      key: const Key('mentor-students'),
                      icon: Icons.school_outlined,
                      tint: K.peach,
                      ink: K.peachInk,
                      title: app.l('My students', 'मेरे छात्र', 'माझे विद्यार्थी'),
                      subtitle: app.l(
                        'Everyone in your groups and chats',
                        'आपके ग्रुप और चैट के सभी छात्र',
                        'तुमच्या गटातील आणि चॅटमधील सर्व विद्यार्थी',
                      ),
                      onTap: () => _push(context, const MenteesScreen()),
                    ),
                    const SizedBox(height: 10),
                    HomeTile(
                      key: const Key('mentor-missions'),
                      icon: app.missionsToSign.isEmpty ? Icons.handyman_outlined : Icons.pending_actions,
                      tint: K.amberTint,
                      ink: K.amber,
                      title: app.l('Missions to sign', 'जाँचने के काम', 'तपासायची कामे'),
                      subtitle: app.missionsToSign.isEmpty
                          ? app.l('No photos waiting', 'कोई फ़ोटो बाकी नहीं', 'कोणताही फोटो बाकी नाही')
                          : app.l(
                              '${app.missionsToSign.length} photos waiting for you',
                              '${app.missionsToSign.length} फ़ोटो आपकी राह देख रहे हैं',
                              '${app.missionsToSign.length} फोटो तुमची वाट पाहत आहेत',
                            ),
                      tag: app.missionsToSign.isEmpty ? null : '${app.missionsToSign.length}',
                      onTap: () async {
                        await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const MentorMissionsScreen()));
                        await app.refreshMentor();
                      },
                    ),
                    const SizedBox(height: 10),
                    HomeTile(
                      key: const Key('mentor-jobs'),
                      icon: Icons.work_outline,
                      tint: K.blueTint,
                      ink: K.blue,
                      title: app.l('Jobs', 'नौकरियाँ', 'नोकऱ्या'),
                      subtitle: app.l(
                        'Openings and local jobs; refer your mentees',
                        'अवसर और स्थानीय काम; अपने छात्रों को भेजें',
                        'संधी आणि स्थानिक काम; तुमच्या विद्यार्थ्यांची शिफारस करा',
                      ),
                      onTap: () => _push(context, const MentorJobsScreen()),
                    ),
                    const SizedBox(height: 10),
                    HomeTile(
                      key: const Key('mentor-modules'),
                      icon: Icons.menu_book_outlined,
                      tint: K.greenTint,
                      ink: K.green,
                      title: app.l('My modules', 'मेरे मॉड्यूल', 'माझे मॉड्यूल'),
                      subtitle: app.l(
                        'Write short courses and sell them',
                        'छोटे कोर्स लिखें और बेचें',
                        'छोटे कोर्स लिहा आणि विका',
                      ),
                      onTap: () => _push(context, const MentorModulesScreen()),
                    ),
                  ],
                ),
              ),
              _section(app.l('My groups', 'मेरे ग्रुप', 'माझे गट')),
              if (_cohorts == null)
                const Padding(padding: EdgeInsets.all(30), child: Center(child: CircularProgressIndicator()))
              else
                for (final c in _cohorts!) _CohortTile(cohort: c, onBack: _load),
              if ((_chats ?? const []).isNotEmpty) ...[
                _section(app.l('Chats with students', 'छात्रों से चैट', 'विद्यार्थ्यांशी चॅट')),
                for (final c in _chats!) _ConversationTile(conversation: c, onBack: _load),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

/// What a mentor sees about a student, with Call, Message, Endorse a skill and Refer to an opening.
class StudentPageScreen extends StatefulWidget {
  const StudentPageScreen({super.key, required this.studentId});

  final String studentId;

  @override
  State<StudentPageScreen> createState() => _StudentPageScreenState();
}

class _StudentPageScreenState extends State<StudentPageScreen> {
  StudentPageData? _page;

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
    final page = await app.api.mentorStudent(widget.studentId, lang: app.lang);
    if (mounted) setState(() => _page = page);
  }

  Future<void> _endorse() async {
    final app = context.profileState;
    final skill = TextEditingController();
    final note = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(app.l('Vouch for a skill', 'हुनर की गवाही', 'कौशल्याची हमी')),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(key: const Key('endorse-skill'), controller: skill, decoration: InputDecoration(labelText: app.l('Skill', 'हुनर', 'कौशल्य'))),
            TextField(key: const Key('endorse-note'), controller: note, decoration: InputDecoration(labelText: app.l('Note', 'टिप्पणी', 'टीप'))),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(app.l('Cancel', 'रद्द', 'रद्द'))),
          FilledButton(key: const Key('endorse-save'), onPressed: () => Navigator.pop(ctx, true), child: Text(app.l('Vouch', 'गवाही दें', 'हमी द्या'))),
        ],
      ),
    );
    if (ok == true && skill.text.trim().isNotEmpty) {
      await app.api.endorse(widget.studentId, skill.text.trim(), note: note.text.trim());
      await _load();
    }
  }

  Future<void> _refer() async {
    final app = context.profileState;
    final jobs = await app.api.mentorJobs();
    if (!mounted) return;
    final chosen = await showDialog<JobData>(
      context: context,
      builder: (ctx) => SimpleDialog(
        title: Text(app.l('Refer to a job', 'किसी नौकरी के लिए भेजें', 'नोकरीसाठी शिफारस')),
        children: [
          for (final j in jobs)
            SimpleDialogOption(
              key: Key('job-${j.id}'),
              onPressed: () => Navigator.pop(ctx, j),
              child: Text([j.title, ?j.employer, ?j.pay].join(' · ')),
            ),
        ],
      ),
    );
    if (chosen != null) {
      try {
        await app.api.referToJob(widget.studentId, chosen);
      } on ApiException catch (e) {
        if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      }
      await _load();
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final p = _page;
    return Scaffold(
      body: SafeArea(
        child: p == null
            ? const Center(child: CircularProgressIndicator())
            : ListView(
                padding: const EdgeInsets.only(bottom: 24),
                children: [
                  ScreenHeader(
                    en: p.person.name,
                    hi: p.person.name,
                    mr: p.person.name,
                    below: Text([p.person.studies, p.person.place].whereType<String>().join(' · '), style: K.small),
                  ),
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 20),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        _CallButton(phone: p.person.phone),
                        const SizedBox(height: 8),
                        FilledButton.icon(
                          key: const Key('message-student'),
                          icon: const Icon(Icons.chat_bubble_outline),
                          label: Text(app.l('Message', 'संदेश', 'संदेश')),
                          onPressed: () async {
                            final chat = await app.api.directChat(p.person.id);
                            if (context.mounted) _push(context, ChatScreen(conversationId: chat.id, title: chat.title));
                          },
                        ),
                        const SizedBox(height: 8),
                        Row(
                          children: [
                            Expanded(
                              child: OutlinedButton.icon(
                                key: const Key('endorse'),
                                icon: const Icon(Icons.verified_outlined),
                                label: Text(app.l('Vouch for a skill', 'हुनर की गवाही', 'कौशल्याची हमी')),
                                onPressed: _endorse,
                              ),
                            ),
                            const SizedBox(width: 8),
                            Expanded(
                              child: OutlinedButton.icon(
                                key: const Key('refer'),
                                icon: const Icon(Icons.send_outlined),
                                label: Text(app.l('Refer', 'भेजें', 'शिफारस')),
                                onPressed: _refer,
                              ),
                            ),
                          ],
                        ),
                        if (p.person.careers.isNotEmpty) ...[
                          const SizedBox(height: 14),
                          Text(app.l('Paths in their plan', 'उनकी योजना के रास्ते', 'त्यांच्या योजनेतील मार्ग'), style: K.tiny),
                          const SizedBox(height: 4),
                          Wrap(spacing: 6, runSpacing: 6, children: [for (final c in p.person.careers) Tag(c, blue: true)]),
                        ],
                      ],
                    ),
                  ),
                  if (p.endorsements.isNotEmpty) ...[
                    _section(app.l('Skills vouched for', 'गवाही दिए हुनर', 'हमी दिलेली कौशल्ये')),
                    for (final e in p.endorsements)
                      ListTile(leading: const Icon(Icons.verified, color: K.green), title: Text(e.skill), subtitle: Text('${e.mentorName} · ${e.note}')),
                  ],
                  if (p.referrals.isNotEmpty) ...[
                    _section(app.l('Referrals', 'भेजे गए अवसर', 'शिफारसी')),
                    for (final r in p.referrals)
                      ListTile(
                        leading: const Icon(Icons.work_outline),
                        title: Text(r.job?.title ?? r.opening?.title ?? ''),
                        subtitle: Text([?r.job?.employer, r.status].join(' · ')),
                      ),
                  ],
                ],
              ),
      ),
    );
  }
}

// ---------------------------------------------------------------- mentor: missions and jobs

/// Mentors: Village Mission photos from their mentees waiting for a decision.
class MentorMissionsScreen extends StatelessWidget {
  const MentorMissionsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final items = app.missionsToSign;
    return Scaffold(
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: app.refreshMentor,
          child: ListView(
            padding: const EdgeInsets.only(bottom: 24),
            children: [
              ScreenHeader(
                en: 'Missions to sign',
                hi: 'जाँचने के काम',
                mr: 'तपासायची कामे',
                below: Text(
                  app.l(
                    'You sign your mentees\' Village Missions. The checks only advise; you decide.',
                    'आप अपने छात्रों के गाँव के काम मानते हैं। जाँच सिर्फ़ सलाह है; फ़ैसला आपका।',
                    'तुम्ही तुमच्या विद्यार्थ्यांची गावातील कामे मान्य करता. तपासणी फक्त सल्ला आहे; निर्णय तुमचा.',
                  ),
                  style: K.small,
                ),
              ),
              if (items.isEmpty)
                Padding(
                  padding: const EdgeInsets.all(20),
                  child: Text(app.l('No photos waiting.', 'कोई फ़ोटो बाकी नहीं।', 'कोणताही फोटो बाकी नाही.'), style: K.small),
                ),
              for (final item in items)
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 0, 20, 10),
                  child: HomeTile(
                    key: Key('sign-${item.taskId}'),
                    icon: item.flags.isEmpty ? Icons.handyman_outlined : Icons.warning_amber_rounded,
                    tint: K.amberTint,
                    ink: K.amber,
                    title: '${item.studentName} · ${item.title}',
                    subtitle: item.flags.isEmpty ? item.cohortName : item.flags.first,
                    onTap: () => _push(context, MissionSignScreen(item: item)),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Mentors: every job they can refer mentees to (organisations' openings and local jobs from WhatsApp).
class MentorJobsScreen extends StatefulWidget {
  const MentorJobsScreen({super.key});

  @override
  State<MentorJobsScreen> createState() => _MentorJobsScreenState();
}

class _MentorJobsScreenState extends State<MentorJobsScreen> {
  List<JobData>? _jobs;
  List<MenteeData> _mentees = const [];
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
      final results = await Future.wait([app.api.mentorJobs(), app.api.mentees(lang: app.lang)]);
      if (!mounted) return;
      setState(() {
        _jobs = results[0] as List<JobData>;
        _mentees = results[1] as List<MenteeData>;
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _refer(JobData job) async {
    final app = context.profileState;
    final note = TextEditingController();
    final picked = <String>{};
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setInner) => AlertDialog(
          title: Text(app.l('Refer to ${job.title}', '${job.title} के लिए भेजें', '${job.title} साठी शिफारस')),
          content: SizedBox(
            width: 360,
            child: _mentees.isEmpty
                ? Text(
                    app.l(
                      'No mentees yet: students in your groups or chats show here.',
                      'अभी कोई छात्र नहीं: आपके ग्रुप या चैट के छात्र यहाँ दिखेंगे।',
                      'अजून विद्यार्थी नाहीत: तुमच्या गटातील किंवा चॅटमधील विद्यार्थी इथे दिसतील.',
                    ),
                  )
                : ListView(
                    shrinkWrap: true,
                    children: [
                      for (final m in _mentees)
                        CheckboxListTile(
                          key: Key('mentee-${m.id}'),
                          value: picked.contains(m.id) || job.referred.contains(m.id),
                          onChanged: job.referred.contains(m.id)
                              ? null
                              : (v) => setInner(() => v == true ? picked.add(m.id) : picked.remove(m.id)),
                          title: Text(m.name),
                          subtitle: Text(
                            job.referred.contains(m.id)
                                ? app.l('Already referred', 'पहले से भेजा', 'आधीच शिफारस केली')
                                : [?m.studies, ...m.careers.take(1)].join(' · '),
                          ),
                        ),
                      TextField(
                        key: const Key('refer-note'),
                        controller: note,
                        maxLength: 300,
                        decoration: InputDecoration(labelText: app.l('Note for them', 'उनके लिए नोट', 'त्यांच्यासाठी टीप')),
                      ),
                    ],
                  ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(app.l('Cancel', 'रद्द', 'रद्द'))),
            FilledButton(
              key: const Key('send-referral'),
              onPressed: picked.isEmpty ? null : () => Navigator.pop(ctx, true),
              child: Text(app.l('Refer', 'भेजें', 'शिफारस करा')),
            ),
          ],
        ),
      ),
    );
    if (ok != true || picked.isEmpty) return;
    try {
      for (final id in picked) {
        await app.api.referToJob(id, job, note: note.text.trim());
      }
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              app.l(
                'Referred ${picked.length}. They see it in the app.',
                '${picked.length} को भेजा। उन्हें ऐप में दिखेगा।',
                '${picked.length} जणांची शिफारस केली. त्यांना ॲपमध्ये दिसेल.',
              ),
            ),
          ),
        );
      }
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final jobs = _jobs;
    return Scaffold(
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: _load,
          child: ListView(
            padding: const EdgeInsets.only(bottom: 24),
            children: [
              ScreenHeader(
                en: 'Jobs',
                hi: 'नौकरियाँ',
                mr: 'नोकऱ्या',
                below: Text(
                  app.l(
                    'Openings from organisations and local jobs from WhatsApp. Your paths and district first.',
                    'संस्थाओं के अवसर और WhatsApp से आए स्थानीय काम। आपके रास्ते और ज़िला पहले।',
                    'संस्थांच्या संधी आणि WhatsApp वरून आलेली स्थानिक कामे. तुमचे मार्ग आणि जिल्हा आधी.',
                  ),
                  style: K.small,
                ),
              ),
              if (_error != null)
                Padding(padding: const EdgeInsets.all(20), child: Text(_error!, style: K.small))
              else if (jobs == null)
                const Padding(padding: EdgeInsets.all(30), child: Center(child: CircularProgressIndicator()))
              else if (jobs.isEmpty)
                Padding(
                  padding: const EdgeInsets.all(20),
                  child: Text(app.l('No jobs yet.', 'अभी कोई नौकरी नहीं।', 'अजून नोकऱ्या नाहीत.'), style: K.small),
                ),
              for (final j in jobs ?? const <JobData>[])
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 0, 20, 10),
                  child: Container(
                    key: Key('job-${j.id}'),
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: K.surface,
                      border: Border.all(color: K.line),
                      borderRadius: BorderRadius.circular(16),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(j.title, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                        const SizedBox(height: 2),
                        Text([?j.employer, ?j.place, ?j.pay].join(' · '), style: K.small),
                        if (j.about.isNotEmpty) ...[const SizedBox(height: 4), Text(j.about, style: K.body)],
                        const SizedBox(height: 8),
                        Wrap(
                          spacing: 6,
                          runSpacing: 6,
                          children: [
                            Tag(j.fromWhatsApp ? app.l('Local, WhatsApp', 'स्थानीय, WhatsApp', 'स्थानिक, WhatsApp') : j.kind),
                            if (j.fitsYourPaths) Tag(app.l('Your paths', 'आपके रास्ते', 'तुमचे मार्ग'), blue: true),
                            if (j.nearYou) Tag(app.l('Your district', 'आपका ज़िला', 'तुमचा जिल्हा'), blue: true),
                            if (j.referred.isNotEmpty)
                              Tag(app.l('${j.referred.length} referred', '${j.referred.length} भेजे', '${j.referred.length} शिफारसी')),
                          ],
                        ),
                        const SizedBox(height: 8),
                        Align(
                          alignment: Alignment.centerRight,
                          child: FilledButton.tonalIcon(
                            key: Key('refer-${j.id}'),
                            icon: const Icon(Icons.send_outlined),
                            label: Text(app.l('Refer a mentee', 'छात्र को भेजें', 'विद्यार्थ्याची शिफारस')),
                            onPressed: () => _refer(j),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------- mentor: my students

/// Mentors: every student under them (group members first, in the order they joined, then one-to-one
/// chats), with where each one stands. A tap opens the student page (Call, Message, Vouch, Refer).
class MenteesScreen extends StatefulWidget {
  const MenteesScreen({super.key});

  @override
  State<MenteesScreen> createState() => _MenteesScreenState();
}

class _MenteesScreenState extends State<MenteesScreen> {
  List<MenteeData>? _mentees;
  String? _error;
  String _query = '';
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
      final found = await app.api.mentees(lang: app.lang);
      if (mounted) setState(() => _mentees = found);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final all = _mentees;
    final q = _query.trim().toLowerCase();
    final shown = all
        ?.where((m) => q.isEmpty || m.name.toLowerCase().contains(q) || (m.studies ?? '').toLowerCase().contains(q))
        .toList();
    return Scaffold(
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: _load,
          child: ListView(
            padding: const EdgeInsets.only(bottom: 24),
            children: [
              ScreenHeader(
                en: 'My students',
                hi: 'मेरे छात्र',
                mr: 'माझे विद्यार्थी',
                below: all == null
                    ? null
                    : Text(
                        app.l(
                          '${all.length} students · ${all.where((m) => m.toSign > 0).length} with a photo to sign',
                          '${all.length} छात्र · ${all.where((m) => m.toSign > 0).length} का फ़ोटो जाँचना है',
                          '${all.length} विद्यार्थी · ${all.where((m) => m.toSign > 0).length} जणांचा फोटो तपासायचा आहे',
                        ),
                        key: const Key('mentees-count'),
                        style: K.small,
                      ),
              ),
              if (all != null && all.length > 5)
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 0, 20, 10),
                  child: TextField(
                    key: const Key('mentee-search'),
                    decoration: InputDecoration(
                      prefixIcon: const Icon(Icons.search),
                      hintText: app.l('Find a student', 'छात्र खोजें', 'विद्यार्थी शोधा'),
                    ),
                    onChanged: (v) => setState(() => _query = v),
                  ),
                ),
              if (_error != null)
                Padding(padding: const EdgeInsets.all(20), child: Text(_error!, style: K.small))
              else if (shown == null)
                const Padding(padding: EdgeInsets.all(30), child: Center(child: CircularProgressIndicator()))
              else if (shown.isEmpty)
                Padding(
                  padding: const EdgeInsets.all(20),
                  child: Text(
                    app.l(
                      'No students yet. Students who join your groups or message you show here.',
                      'अभी कोई छात्र नहीं। आपके ग्रुप से जुड़ने वाले या आपको संदेश भेजने वाले छात्र यहाँ दिखेंगे।',
                      'अजून विद्यार्थी नाहीत. तुमच्या गटात सामील होणारे किंवा तुम्हाला संदेश पाठवणारे विद्यार्थी इथे दिसतील.',
                    ),
                    style: K.small,
                  ),
                ),
              for (final m in shown ?? const <MenteeData>[]) _MenteeTile(mentee: m, onBack: _load),
            ],
          ),
        ),
      ),
    );
  }
}

class _MenteeTile extends StatelessWidget {
  const _MenteeTile({required this.mentee, required this.onBack});

  final MenteeData mentee;
  final Future<void> Function() onBack;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final m = mentee;
    final line = [?m.studies, ?m.place].join(' · ');
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 0, 20, 10),
      child: Material(
        key: Key('mentee-${m.id}'),
        color: K.surface,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16), side: const BorderSide(color: K.line)),
        child: InkWell(
          borderRadius: BorderRadius.circular(16),
          onTap: () async {
            await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => StudentPageScreen(studentId: m.id)));
            await onBack();
          },
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                CircleAvatar(
                  backgroundColor: K.peach,
                  child: Text(m.name.isEmpty ? '?' : m.name[0].toUpperCase(), style: const TextStyle(color: K.peachInk)),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(m.name, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                      if (line.isNotEmpty) Text(line, style: K.small),
                      Text(
                        m.via == 'chat'
                            ? app.l('One-to-one chat', 'सीधी चैट', 'थेट चॅट')
                            : m.cohorts.join(', '),
                        style: K.tiny,
                      ),
                      const SizedBox(height: 6),
                      Wrap(
                        spacing: 6,
                        runSpacing: 6,
                        children: [
                          if (m.toSign > 0)
                            Tag(app.l('${m.toSign} photo to sign', '${m.toSign} फ़ोटो जाँचें', '${m.toSign} फोटो तपासा')),
                          Tag(
                            m.hasCard
                                ? app.l('Card made', 'कार्ड बना', 'कार्ड तयार')
                                : app.l('No card yet', 'अभी कार्ड नहीं', 'अजून कार्ड नाही'),
                            blue: m.hasCard,
                          ),
                          if (m.proofs > 0)
                            Tag(app.l('${m.proofs} Proof of Skill', '${m.proofs} हुनर का सबूत', '${m.proofs} कौशल्याचा पुरावा'), blue: true),
                          if (m.vouched > 0) Tag(app.l('${m.vouched} vouched', '${m.vouched} गवाही', '${m.vouched} हमी')),
                          if (m.referrals > 0)
                            Tag(app.l('${m.referrals} referred', '${m.referrals} भेजे', '${m.referrals} शिफारसी')),
                        ],
                      ),
                    ],
                  ),
                ),
                if (m.phone != null)
                  IconButton(
                    key: Key('call-${m.id}'),
                    tooltip: app.l('Call', 'कॉल करें', 'कॉल करा'),
                    icon: const Icon(Icons.call_outlined, color: K.green),
                    onPressed: () => callNumber(m.phone!),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
