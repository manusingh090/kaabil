// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/theme.dart';
import '../app.dart';
import '../ui.dart';
import 'studies_screen.dart';

/// The student's own profile: see it, change it, or delete it (with the card and the conversations).
class ProfileScreen extends StatefulWidget {
  const ProfileScreen({super.key});

  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  bool _editing = false;
  bool _busy = false;
  String? _error;
  final _daily = TextEditingController();
  final _interests = TextEditingController();
  final _skills = TextEditingController();
  final _goals = TextEditingController();
  final _proud = TextEditingController();

  @override
  void dispose() {
    for (final c in [_daily, _interests, _skills, _goals, _proud]) {
      c.dispose();
    }
    super.dispose();
  }

  static List<String> _list(String text) => text.split(',').map((s) => s.trim()).where((s) => s.isNotEmpty).toList();

  void _startEdit(ProfileFields f) => setState(() {
    _daily.text = f.dailyLife ?? '';
    _interests.text = f.interests.join(', ');
    _skills.text = f.skills.join(', ');
    _goals.text = f.goals.join(', ');
    _proud.text = f.proudMoment ?? '';
    _editing = true;
    _error = null;
  });

  Future<void> _run(Future<void> Function() action, {bool closeAfter = false}) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await action();
      if (closeAfter && mounted) {
        Navigator.of(context).pop();
        return;
      }
      setState(() => _editing = false);
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _confirmDelete() async {
    final app = context.profileState;
    final yes = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(app.l('Delete your profile?', 'प्रोफ़ाइल मिटाएँ?', 'प्रोफाइल हटवायची?')),
        content: Text(
          app.l(
            'Your profile, your Kaabil Card and your answers will be deleted. This cannot be undone.',
            'आपकी प्रोफ़ाइल, काबिल कार्ड और आपके जवाब मिट जाएँगे। यह वापस नहीं होगा।',
            'तुमची प्रोफाइल, काबिल कार्ड आणि उत्तरे हटवली जातील. हे परत होणार नाही.',
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(app.l('Keep', 'रहने दें', 'ठेवा'))),
          FilledButton(
            key: const Key('confirm-delete'),
            style: FilledButton.styleFrom(backgroundColor: K.red),
            onPressed: () => Navigator.pop(ctx, true),
            child: Text(app.l('Delete', 'मिटाएँ', 'हटवा')),
          ),
        ],
      ),
    );
    if (yes == true) await _run(app.deleteProfile, closeAfter: true);
  }

  void _openStudies() => Navigator.of(context).push(
    MaterialPageRoute<void>(
      builder: (_) => StudiesScreen(initial: context.profileState.profile?.studies ?? const Studies()),
    ),
  );

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final profile = app.profile;
    if (profile == null) return const Scaffold(body: Center(child: CircularProgressIndicator()));
    final f = profile.fields;
    final labels = (
      daily: app.l('Daily life', 'रोज़ का दिन', 'रोजचा दिवस'),
      interests: app.l('Interests', 'रुचियाँ', 'आवडी'),
      skills: app.l('Skills', 'हुनर', 'कौशल्ये'),
      goals: app.l('Goals', 'लक्ष्य', 'ध्येय'),
      proud: app.l('Proud moment', 'गर्व का पल', 'अभिमानाचा क्षण'),
    );
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: ListView(
              padding: const EdgeInsets.only(bottom: 24),
              children: [
                const ScreenHeader(en: 'My profile', hi: 'मेरी प्रोफ़ाइल', mr: 'माझी प्रोफाइल'),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      if (!_editing) ...[
                        Align(
                          alignment: Alignment.centerLeft,
                          child: StatusBadge(verified: profile.verified),
                        ),
                        if (profile.status == 'changes_requested' && (profile.teacherNote?.isNotEmpty ?? false)) ...[
                          const SizedBox(height: 12),
                          Container(
                            key: const Key('teacher-note'),
                            padding: const EdgeInsets.all(14),
                            decoration: BoxDecoration(color: K.amberTint, borderRadius: BorderRadius.circular(20)),
                            child: Text(
                              '${app.l('Your teacher asks', 'टीचर का कहना है', 'शिक्षक म्हणतात')}: ${profile.teacherNote}',
                              style: const TextStyle(fontSize: 15, color: K.amberInk),
                            ),
                          ),
                        ],
                        const SizedBox(height: 12),
                        _StudiesCard(studies: profile.studies, onEdit: _busy ? null : _openStudies),
                        const SizedBox(height: 12),
                        Container(
                          padding: const EdgeInsets.fromLTRB(16, 16, 16, 2),
                          decoration: BoxDecoration(
                            color: K.surface,
                            border: Border.all(color: K.line),
                            borderRadius: BorderRadius.circular(20),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              _Row(labels.daily, text: f.dailyLife),
                              _Row(labels.interests, items: f.interests),
                              _Row(labels.skills, items: f.skills),
                              _Row(labels.goals, items: f.goals),
                              _Row(labels.proud, text: f.proudMoment),
                            ],
                          ),
                        ),
                        const SizedBox(height: 20),
                        FilledButton.icon(
                          key: const Key('edit'),
                          icon: const Icon(Icons.edit),
                          label: Text(app.l('Change', 'बदलें', 'बदला')),
                          onPressed: _busy ? null : () => _startEdit(f),
                        ),
                        const SizedBox(height: 8),
                        OutlinedButton.icon(
                          key: const Key('delete'),
                          style: OutlinedButton.styleFrom(foregroundColor: K.red),
                          icon: const Icon(Icons.delete_outline),
                          label: Text(app.l('Delete profile', 'प्रोफ़ाइल मिटाएँ', 'प्रोफाइल हटवा')),
                          onPressed: _busy ? null : _confirmDelete,
                        ),
                      ] else ...[
                        Text(
                          app.l(
                            'Separate items with commas.',
                            'चीज़ों को कॉमा से अलग करें।',
                            'गोष्टी स्वल्पविरामाने वेगळ्या करा.',
                          ),
                          style: const TextStyle(color: K.muted),
                        ),
                        const SizedBox(height: 12),
                        TextField(
                          key: const Key('f-daily'),
                          controller: _daily,
                          maxLength: 500,
                          maxLines: 3,
                          decoration: InputDecoration(labelText: labels.daily),
                        ),
                        const SizedBox(height: 8),
                        TextField(
                          key: const Key('f-interests'),
                          controller: _interests,
                          decoration: InputDecoration(labelText: labels.interests),
                        ),
                        const SizedBox(height: 16),
                        TextField(
                          key: const Key('f-skills'),
                          controller: _skills,
                          decoration: InputDecoration(labelText: labels.skills),
                        ),
                        const SizedBox(height: 16),
                        TextField(
                          key: const Key('f-goals'),
                          controller: _goals,
                          decoration: InputDecoration(labelText: labels.goals),
                        ),
                        const SizedBox(height: 16),
                        TextField(
                          key: const Key('f-proud'),
                          controller: _proud,
                          maxLength: 500,
                          maxLines: 3,
                          decoration: InputDecoration(labelText: labels.proud),
                        ),
                        const SizedBox(height: 12),
                        Text(
                          app.l(
                            'After a change, your teacher checks it again.',
                            'बदलने के बाद टीचर फिर से जाँचेंगे।',
                            'बदलल्यानंतर शिक्षक पुन्हा तपासतील.',
                          ),
                          style: const TextStyle(color: K.muted),
                        ),
                        const SizedBox(height: 12),
                        Row(
                          children: [
                            Expanded(
                              child: FilledButton(
                                key: const Key('save'),
                                onPressed: _busy
                                    ? null
                                    : () => _run(
                                        () => app.saveProfile(
                                          ProfileFields(
                                            dailyLife: _daily.text,
                                            interests: _list(_interests.text),
                                            skills: _list(_skills.text),
                                            goals: _list(_goals.text),
                                            proudMoment: _proud.text,
                                          ),
                                        ),
                                      ),
                                child: Text(app.l('Save', 'सेव करें', 'सेव्ह करा')),
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: OutlinedButton(
                                onPressed: _busy ? null : () => setState(() => _editing = false),
                                child: Text(app.l('Cancel', 'रद्द करें', 'रद्द करा')),
                              ),
                            ),
                          ],
                        ),
                      ],
                      if (_error != null) ...[
                        const SizedBox(height: 12),
                        Text(
                          _error!,
                          key: const Key('profile-error'),
                          style: const TextStyle(color: K.red),
                        ),
                      ],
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

class _Row extends StatelessWidget {
  const _Row(this.label, {this.text, this.items = const []});

  final String label;
  final String? text;
  final List<String> items;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 14),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(fontSize: 13, color: K.muted, fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 6),
        if (items.isNotEmpty)
          Wrap(spacing: 6, runSpacing: 6, children: [for (final item in items) Tag(item)])
        else
          Text(text ?? '-', style: const TextStyle(fontSize: 16, height: 1.4)),
      ],
    ),
  );
}

/// Class or course and place, with a button to change them.
class _StudiesCard extends StatelessWidget {
  const _StudiesCard({required this.studies, required this.onEdit});

  final Studies studies;
  final VoidCallback? onEdit;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final line = studiesLine(app, studies);
    final place = placeLine(studies);
    return Container(
      padding: const EdgeInsets.fromLTRB(16, 12, 8, 12),
      decoration: BoxDecoration(
        color: K.surface,
        border: Border.all(color: K.line),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        children: [
          Container(
            width: 44,
            height: 44,
            decoration: BoxDecoration(color: K.blueTint, borderRadius: BorderRadius.circular(14)),
            child: const Icon(Icons.school_outlined, color: K.blue),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  app.l('My studies', 'मेरी पढ़ाई', 'माझे शिक्षण'),
                  style: const TextStyle(fontSize: 13, color: K.muted, fontWeight: FontWeight.w700),
                ),
                Text(
                  line ?? app.l('Not added yet', 'अभी नहीं जोड़ा', 'अजून जोडले नाही'),
                  key: const Key('studies-line'),
                  style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
                ),
                if (place != null) Text(place, style: const TextStyle(fontSize: 14, color: K.muted)),
              ],
            ),
          ),
          TextButton(key: const Key('edit-studies'), onPressed: onEdit, child: Text(app.l('Change', 'बदलें', 'बदला'))),
        ],
      ),
    );
  }
}
