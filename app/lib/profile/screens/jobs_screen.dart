import 'dart:async';

import 'package:file_selector/file_selector.dart';
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../app.dart';
import '../state.dart';
import 'hires_screen.dart';

const _fields = [
  ('shop', 'Shop name', 'दुकान का नाम', 'दुकानाचे नाव'),
  ('role', 'Job title', 'काम', 'काम'),
  ('village', 'Village or town', 'गाँव या शहर', 'गाव किंवा शहर'),
  ('days', 'Working days', 'काम के दिन', 'कामाचे दिवस'),
  ('hours', 'Shift hours', 'काम का समय', 'कामाची वेळ'),
  ('openings', 'Openings', 'रिक्तियाँ', 'रिक्त जागा'),
  ('pay', 'Pay in rupees', 'वेतन (रुपये)', 'वेतन (रुपये)'),
];
const _periods = {
  'hour': ('hour', 'घंटा', 'तास'),
  'day': ('day', 'दिन', 'दिवस'),
  'week': ('week', 'सप्ताह', 'आठवडा'),
  'month': ('month', 'महीना', 'महिना'),
  'task': ('task', 'काम', 'काम'),
};

String _periodLabel(ProfileState app, String? key) {
  final p = _periods[key];
  return p == null ? '' : app.l(p.$1, p.$2, p.$3);
}

class JobsScreen extends StatefulWidget {
  const JobsScreen({super.key, this.employer = false});
  final bool employer;

  @override
  State<JobsScreen> createState() => _JobsScreenState();
}

class _JobsScreenState extends State<JobsScreen> {
  List<VillageJob>? jobs;
  String? error;
  Timer? poll;
  bool loading = false;
  final busy = <String>{};

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (jobs == null && error == null && !loading) _load();
  }

  @override
  void dispose() {
    poll?.cancel();
    super.dispose();
  }

  Future<void> _load() async {
    if (loading) return;
    loading = true;
    poll?.cancel();
    final api = context.profileState.api;
    try {
      final rows = await (widget.employer ? api.employerJobs() : api.availableJobs());
      if (!mounted) return;
      setState(() {
        jobs = rows;
        error = null;
      });
      if (widget.employer && rows.any((j) => j.status == 'processing' || j.status == 'queued')) {
        poll = Timer(const Duration(seconds: 3), _load);
      }
    } on ApiException catch (e) {
      if (mounted) setState(() => error = e.message);
    } finally {
      loading = false;
    }
  }

  Future<void> _action(VillageJob job, Future<void> Function() change) async {
    if (busy.contains(job.id)) return;
    setState(() => busy.add(job.id));
    try {
      await change();
      if (mounted) await _load();
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      }
    } finally {
      if (mounted) setState(() => busy.remove(job.id));
    }
  }

  Future<void> _attach(VillageJob job, ProfileState app) async {
    try {
      const types = XTypeGroup(
        label: 'Audio',
        extensions: ['ogg', 'opus', 'm4a', 'wav', 'mp3', 'aac', 'amr', 'webm', 'flac'],
        mimeTypes: ['audio/*'],
        uniformTypeIdentifiers: ['public.audio'],
      );
      final file = await openFile(acceptedTypeGroups: [types]);
      if (file == null || !mounted) return;
      if (await file.length() > 8 * 1024 * 1024) {
        throw ApiException(
          413,
          'audio_too_large',
          app.l('Choose audio under 8 MB.', '8 MB तक की ऑडियो चुनें।', '8 MB पर्यंतचा ऑडिओ निवडा.'),
        );
      }
      await app.api.attachJobAudio(job.id, await file.readAsBytes(), file.name);
    } on ApiException {
      rethrow;
    } catch (_) {
      throw ApiException(
        0,
        'file_error',
        app.l('Could not read that recording.', 'रिकॉर्डिंग पढ़ नहीं सके।', 'रेकॉर्डिंग वाचता आली नाही.'),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final title = widget.employer
        ? app.l('My vacancies', 'मेरी नौकरियाँ', 'माझ्या नोकऱ्या')
        : app.l('Available jobs', 'उपलब्ध नौकरियाँ', 'उपलब्ध नोकऱ्या');
    return Scaffold(
      appBar: AppBar(
        title: Text(title),
        actions: [
          IconButton(
            tooltip: app.l('Refresh', 'रीफ़्रेश', 'रिफ्रेश'),
            icon: const Icon(Icons.refresh),
            onPressed: _load,
          ),
          if (widget.employer)
            IconButton(
              tooltip: app.l('Sign out', 'लॉग आउट', 'बाहेर पडा'),
              icon: const Icon(Icons.logout),
              onPressed: app.signOut,
            ),
        ],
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
                if (error != null) Text(error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                if (jobs == null && error == null) const Center(child: CircularProgressIndicator()),
                if (jobs?.isEmpty == true)
                  Text(
                    widget.employer
                        ? app.l(
                            'Send a voice note to the Kaabil WhatsApp number, then refresh here to review your vacancy.',
                            'काबिल के WhatsApp नंबर पर वॉइस नोट भेजें, फिर नौकरी देखने के लिए रीफ़्रेश करें।',
                            'काबिलच्या WhatsApp क्रमांकावर व्हॉइस नोट पाठवा आणि नोकरी पाहण्यासाठी रिफ्रेश करा.',
                          )
                        : app.l(
                            'No vacancies are open yet.',
                            'अभी कोई नौकरी उपलब्ध नहीं है।',
                            'सध्या नोकऱ्या उपलब्ध नाहीत.',
                          ),
                  ),
                for (final job in jobs ?? <VillageJob>[]) _card(app, job),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _card(ProfileState app, VillageJob j) {
    final d = j.details;
    final draft = j.status == 'draft';
    final active = j.status == 'published';
    final disabled = busy.contains(j.id);
    final period = _periodLabel(app, d['period'] as String?);
    final status = switch (j.status) {
      'queued' ||
      'processing' => app.l('Reading voice note…', 'वॉइस नोट पढ़ रहे हैं…', 'व्हॉइस नोट वाचत आहे…'),
      'draft' => app.l('Needs your confirmation', 'आपकी पुष्टि चाहिए', 'तुमची पुष्टी हवी'),
      'closed' => app.l('Closed', 'बंद', 'बंद'),
      _ => app.l('Published', 'प्रकाशित', 'प्रकाशित'),
    };
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              d['role'] as String? ?? app.l('Vacancy', 'नौकरी', 'नोकरी'),
              style: Theme.of(context).textTheme.titleLarge,
            ),
            Text([d['shop'], d['village']].whereType<String>().join(' · ')),
            if (d['pay'] != null) Text('₹${d['pay']}${period.isEmpty ? '' : ' / $period'}'),
            if (d['days'] != null || d['hours'] != null)
              Text([d['days'], d['hours']].whereType<String>().join(' · ')),
            if (d['openings'] != null)
              Text('${app.l('Openings', 'रिक्तियाँ', 'रिक्त जागा')}: ${d['openings']}'),
            if (widget.employer) ...[
              Text(status),
              if (active || j.status == 'closed')
                OutlinedButton.icon(
                  key: Key('students-${j.id}'),
                  icon: const Icon(Icons.groups_outlined),
                  label: Text(
                    '${app.l('Interested students', 'इच्छुक छात्र', 'इच्छुक विद्यार्थी')}: ${j.interestedCount}',
                  ),
                  onPressed: () => Navigator.push(
                    context,
                    MaterialPageRoute<void>(
                      builder: (_) => HiresScreen(jobId: j.id, title: d['role'] as String? ?? ''),
                    ),
                  ),
                ),
              if (draft)
                FilledButton(
                  onPressed: disabled
                      ? null
                      : () async {
                          final changed = await Navigator.push<bool>(
                            context,
                            MaterialPageRoute(builder: (_) => _Review(job: j)),
                          );
                          if (changed == true && mounted) await _load();
                        },
                  child: Text(app.l('Review vacancy', 'नौकरी जाँचें', 'नोकरी तपासा')),
                ),
              if (draft && j.note.isNotEmpty && j.transcript.isEmpty)
                OutlinedButton.icon(
                  onPressed: disabled ? null : () => _action(j, () => _attach(j, app)),
                  icon: const Icon(Icons.attach_file),
                  label: Text(
                    disabled
                        ? app.l('Reading recording…', 'रिकॉर्डिंग पढ़ रहे हैं…', 'रेकॉर्डिंग वाचत आहे…')
                        : app.l('Attach voice note', 'वॉइस नोट जोड़ें', 'व्हॉइस नोट जोडा'),
                  ),
                ),
              if (active || draft)
                TextButton(
                  onPressed: disabled ? null : () => _action(j, () => app.api.closeJob(j.id)),
                  child: Text(
                    active
                        ? app.l('Position filled', 'पद भर गया', 'जागा भरली')
                        : app.l('Discard draft', 'ड्राफ़्ट हटाएँ', 'मसुदा रद्द करा'),
                  ),
                ),
            ] else
              FilledButton(
                onPressed: j.interested || disabled
                    ? null
                    : () => _action(j, () => app.api.expressJobInterest(j.id)),
                child: Text(
                  j.interested
                      ? app.l('Interest recorded', 'रुचि दर्ज है', 'स्वारस्य नोंदले')
                      : app.l("I'm interested", 'मुझे रुचि है', 'मला स्वारस्य आहे'),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _Review extends StatefulWidget {
  const _Review({required this.job});
  final VillageJob job;
  @override
  State<_Review> createState() => _ReviewState();
}

class _ReviewState extends State<_Review> {
  final form = GlobalKey<FormState>();
  late final Map<String, TextEditingController> fields;
  String? period, error;
  bool saving = false;

  @override
  void initState() {
    super.initState();
    fields = {
      for (final f in _fields) f.$1: TextEditingController(text: widget.job.details[f.$1]?.toString() ?? ''),
    };
    period = widget.job.details['period'] as String?;
  }

  @override
  void dispose() {
    for (final field in fields.values) {
      field.dispose();
    }
    super.dispose();
  }

  Future<void> _publish() async {
    if (saving || !form.currentState!.validate()) return;
    final api = context.profileState.api;
    final data = <String, dynamic>{
      for (final f in fields.entries) f.key: f.value.text.trim(),
      'period': period,
    };
    for (final k in ['openings', 'pay']) {
      data[k] = int.parse(fields[k]!.text.trim());
    }
    setState(() {
      saving = true;
      error = null;
    });
    try {
      await api.publishJob(widget.job.id, data);
      if (mounted) Navigator.pop(context, true);
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          error = e.message;
          saving = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final required = app.l('Please fill this in', 'कृपया भरें', 'कृपया भरा');
    return Scaffold(
      appBar: AppBar(title: Text(app.l('Review vacancy', 'नौकरी जाँचें', 'नोकरी तपासा'))),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 560),
          child: Form(
            key: form,
            child: ListView(
              padding: const EdgeInsets.all(20),
              children: [
                if (widget.job.note.isNotEmpty) Text(widget.job.note),
                if (widget.job.transcript.isNotEmpty) ...[
                  Text(
                    app.l('What we heard', 'हमने यह सुना', 'आम्हाला हे ऐकू आले'),
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  Text(widget.job.transcript),
                ],
                for (final f in _fields)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 6),
                    child: TextFormField(
                      controller: fields[f.$1],
                      enabled: !saving,
                      decoration: InputDecoration(labelText: app.l(f.$2, f.$3, f.$4)),
                      keyboardType: ['openings', 'pay'].contains(f.$1)
                          ? TextInputType.number
                          : TextInputType.text,
                      validator: (raw) {
                        final value = raw?.trim() ?? '';
                        if (value.isEmpty) return required;
                        if (f.$1 == 'openings' || f.$1 == 'pay') {
                          final n = int.tryParse(value);
                          if (n == null || n < 1 || n > (f.$1 == 'openings' ? 1000 : 10000000)) {
                            return app.l(
                              'Enter a valid whole number',
                              'सही पूर्ण संख्या भरें',
                              'योग्य पूर्ण संख्या भरा',
                            );
                          }
                        } else if (value.length > 160) {
                          return app.l(
                            'Use up to 160 characters',
                            '160 अक्षर तक लिखें',
                            '160 अक्षरांपर्यंत लिहा',
                          );
                        }
                        return null;
                      },
                    ),
                  ),
                DropdownButtonFormField<String>(
                  initialValue: period,
                  decoration: InputDecoration(labelText: app.l('Pay per', 'वेतन प्रति', 'वेतन प्रति')),
                  items: [
                    for (final p in _periods.keys)
                      DropdownMenuItem(value: p, child: Text(_periodLabel(app, p))),
                  ],
                  onChanged: saving ? null : (v) => setState(() => period = v),
                  validator: (v) => v == null ? required : null,
                ),
                if (error != null) Text(error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                const SizedBox(height: 16),
                FilledButton(
                  onPressed: saving ? null : _publish,
                  child: Text(
                    app.l('Confirm and publish', 'पुष्टि करके पोस्ट करें', 'पुष्टी करून प्रकाशित करा'),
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
