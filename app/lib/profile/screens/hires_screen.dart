import 'dart:typed_data';

// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/theme.dart';
import '../app.dart';
import '../state.dart';
import 'mentor_screens.dart' show callNumber;

/// The employer's students for one vacancy: who they are (first name, class or course, place, Kaabil
/// Card skills), Accept or No, and once a photo of the work comes in, the Proof Checker's advice with
/// Confirm or Ask for a new photo. A student's number shows only after Accept.
class HiresScreen extends StatefulWidget {
  const HiresScreen({super.key, required this.jobId, required this.title});

  final String jobId;
  final String title;

  @override
  State<HiresScreen> createState() => _HiresScreenState();
}

class _HiresScreenState extends State<HiresScreen> {
  List<HireData>? _hires;
  String? _error;
  final _busy = <String>{};

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_hires == null && _error == null) _load();
  }

  Future<void> _load() async {
    try {
      final hires = await context.profileState.api.employerHires(jobId: widget.jobId);
      if (mounted) {
        setState(() {
          _hires = hires;
          _error = null;
        });
      }
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _run(HireData h, Future<void> Function() change) async {
    if (_busy.contains(h.id)) return;
    setState(() => _busy.add(h.id));
    try {
      await change();
      await _load();
    } on ApiException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => _busy.remove(h.id));
    }
  }

  Future<void> _askAgain(ProfileState app, HireData h) async {
    final note = await showDialog<String>(context: context, builder: (_) => const _NoteDialog());
    if (note == null || note.trim().isEmpty) return;
    await _run(h, () => app.api.confirmHire(h.id, done: false, note: note.trim()));
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final hires = _hires;
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.title),
        actions: [IconButton(tooltip: app.l('Refresh', 'रीफ़्रेश', 'रिफ्रेश'), icon: const Icon(Icons.refresh), onPressed: _load)],
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 560),
          child: RefreshIndicator(
            onRefresh: _load,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.all(16),
              children: [
                if (_error != null) Text(_error!, style: const TextStyle(color: K.red)),
                if (hires == null && _error == null) const Center(child: CircularProgressIndicator()),
                if (hires != null && hires.isEmpty)
                  Text(
                    app.l(
                      'No students yet. When a student taps "I\'m interested", they show here.',
                      'अभी कोई छात्र नहीं। जब कोई छात्र "मुझे रुचि है" दबाएगा, वह यहाँ दिखेगा।',
                      'अजून कोणी विद्यार्थी नाही. विद्यार्थ्याने "मला स्वारस्य आहे" दाबल्यावर ते इथे दिसतील.',
                    ),
                    key: const Key('no-hires'),
                  ),
                for (final h in hires ?? const <HireData>[]) ...[_card(app, h), const SizedBox(height: 12)],
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _card(ProfileState app, HireData h) {
    final busy = _busy.contains(h.id);
    final status = switch (h.status) {
      'interested' => app.l('Wants this job', 'यह काम चाहते हैं', 'हे काम हवे आहे'),
      'accepted' => app.l('Accepted: doing the work', 'चुने गए: काम कर रहे हैं', 'निवड झाली: काम करत आहेत'),
      'declined' => app.l('Not taken', 'नहीं लिया', 'घेतले नाही'),
      'proof_sent' => app.l('Photo of the work: check it', 'काम की फ़ोटो: जाँचिए', 'कामाचा फोटो: तपासा'),
      'redo' => app.l('Asked for a new photo', 'नई फ़ोटो माँगी', 'नवीन फोटो मागितला'),
      'confirmed' => app.l('Work confirmed', 'काम की पुष्टि हुई', 'कामाची पुष्टी झाली'),
      _ => h.status,
    };
    final check = h.check;
    return Card(
      key: Key('hire-${h.id}'),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(child: Text(h.firstName, style: K.display(20))),
                if (h.cardVerified)
                  Tooltip(
                    message: app.l('Card checked by a teacher', 'टीचर ने कार्ड जाँचा', 'शिक्षकांनी कार्ड तपासले'),
                    child: const Icon(Icons.verified, color: K.green),
                  ),
              ],
            ),
            if (h.studies != null || h.place != null)
              Text([h.studies, h.place].whereType<String>().join(' · '), style: K.small),
            if (h.skills.isNotEmpty) ...[
              const SizedBox(height: 6),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: [for (final s in h.skills) Chip(label: Text(s), visualDensity: VisualDensity.compact)],
              ),
            ],
            const SizedBox(height: 6),
            Text(status, key: Key('hire-status-${h.id}'), style: const TextStyle(fontWeight: FontWeight.w700)),
            if (h.phone != null)
              Align(
                alignment: Alignment.centerLeft,
                child: TextButton.icon(
                  key: Key('call-student-${h.id}'),
                  icon: const Icon(Icons.call),
                  label: Text(h.phone!),
                  onPressed: () => callNumber(h.phone!),
                ),
              ),
            if (h.status == 'interested') ...[
              const SizedBox(height: 8),
              Row(
                children: [
                  Expanded(
                    child: FilledButton(
                      key: Key('accept-${h.id}'),
                      onPressed: busy ? null : () => _run(h, () => app.api.decideHire(h.id, accept: true)),
                      child: Text(app.l('Accept', 'स्वीकार करें', 'स्वीकारा')),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: OutlinedButton(
                      key: Key('decline-${h.id}'),
                      onPressed: busy ? null : () => _run(h, () => app.api.decideHire(h.id, accept: false)),
                      child: Text(app.l('No', 'नहीं', 'नाही')),
                    ),
                  ),
                ],
              ),
            ],
            if (check != null && (h.status == 'proof_sent' || h.status == 'confirmed' || h.status == 'redo')) ...[
              const SizedBox(height: 10),
              _ProofPhoto(hireId: h.id),
              const SizedBox(height: 8),
              _CheckSummary(check: check),
              for (final f in h.flags)
                Padding(
                  padding: const EdgeInsets.only(top: 4),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Icon(Icons.warning_amber_rounded, color: K.amber, size: 18),
                      const SizedBox(width: 6),
                      Expanded(child: Text(f, style: K.small)),
                    ],
                  ),
                ),
              if (check.whatItShows.isNotEmpty) ...[
                const SizedBox(height: 4),
                Text('“${check.whatItShows}”', style: K.small),
              ],
            ],
            if (h.status == 'proof_sent') ...[
              const SizedBox(height: 10),
              FilledButton.icon(
                key: Key('confirm-${h.id}'),
                icon: const Icon(Icons.verified),
                onPressed: busy ? null : () => _run(h, () => app.api.confirmHire(h.id, done: true)),
                label: Text(app.l('Work done: confirm', 'काम पूरा: पुष्टि करें', 'काम पूर्ण: पुष्टी करा')),
              ),
              const SizedBox(height: 6),
              OutlinedButton.icon(
                key: Key('redo-${h.id}'),
                icon: const Icon(Icons.replay),
                onPressed: busy ? null : () => _askAgain(app, h),
                label: Text(app.l('Ask for a new photo', 'नई फ़ोटो माँगें', 'नवीन फोटो मागा')),
              ),
            ],
            if (h.status == 'redo' && (h.employerNote ?? '').isNotEmpty)
              Text('${app.l('You asked', 'आपने माँगा', 'तुम्ही मागितले')}: ${h.employerNote}', style: K.small),
          ],
        ),
      ),
    );
  }
}

/// "Looks fine" or "Look closely: N things to check", worked out on the server. Advice only.
class _CheckSummary extends StatelessWidget {
  const _CheckSummary({required this.check});

  final ProofCheckData check;

  @override
  Widget build(BuildContext context) {
    final fine = check.look == 'fine';
    final color = fine ? K.green : K.amber;
    return Container(
      key: const Key('hire-summary'),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(color: color.withValues(alpha: 0.12), borderRadius: BorderRadius.circular(12)),
      child: Row(
        children: [
          Icon(fine ? Icons.check_circle : Icons.error_outline, color: color),
          const SizedBox(width: 8),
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

class _ProofPhoto extends StatefulWidget {
  const _ProofPhoto({required this.hireId});

  final String hireId;

  @override
  State<_ProofPhoto> createState() => _ProofPhotoState();
}

class _ProofPhotoState extends State<_ProofPhoto> {
  Future<List<int>>? _photo;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _photo ??= context.profileState.api.hirePhoto(widget.hireId);
  }

  @override
  Widget build(BuildContext context) => ClipRRect(
    borderRadius: BorderRadius.circular(12),
    child: FutureBuilder<List<int>>(
      future: _photo,
      builder: (context, snap) => snap.hasData
          ? Image.memory(Uint8List.fromList(snap.data!), key: const Key('hire-photo'), fit: BoxFit.cover)
          : Container(
              height: 160,
              color: K.greyTint,
              alignment: Alignment.center,
              child: snap.hasError ? const Icon(Icons.broken_image_outlined) : const CircularProgressIndicator(),
            ),
    ),
  );
}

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
      title: Text(app.l('What should the new photo show?', 'नई फ़ोटो में क्या दिखे?', 'नवीन फोटोमध्ये काय दिसावे?')),
      content: TextField(
        key: const Key('redo-note'),
        controller: _note,
        maxLength: 300,
        autofocus: true,
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: Text(app.l('Cancel', 'रद्द करें', 'रद्द करा'))),
        FilledButton(
          key: const Key('redo-send'),
          onPressed: () => Navigator.pop(context, _note.text),
          child: Text(app.l('Send', 'भेजें', 'पाठवा')),
        ),
      ],
    );
  }
}
