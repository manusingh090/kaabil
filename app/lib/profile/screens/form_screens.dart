// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:file_selector/file_selector.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../app/theme.dart';
import '../../platform/voice/voice.dart';
import '../app.dart';
import '../state.dart';
import '../ui.dart';
import 'know_me_screen.dart' show Recorder;

/// Picks one file; tests pass their own. Returns null when the student cancels.
typedef FilePick = Future<({String name, List<int> bytes})?> Function(List<String> extensions);

Future<({String name, List<int> bytes})?> pickFile(List<String> extensions) async {
  final file = await openFile(acceptedTypeGroups: [XTypeGroup(label: 'Files', extensions: extensions)]);
  if (file == null) return null;
  return (name: file.name, bytes: await file.readAsBytes());
}

void _say(BuildContext context, String text) =>
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

String _error(Object e) => e is ApiException ? e.message : '$e';

/// Fill a form: the student's forms, a button to upload a new one, and the way to My documents.
class FormsScreen extends StatefulWidget {
  const FormsScreen({super.key, this.pick = pickFile});

  final FilePick pick;

  @override
  State<FormsScreen> createState() => _FormsScreenState();
}

class _FormsScreenState extends State<FormsScreen> {
  List<FormSummaryData>? _forms;
  bool _busy = false;
  String? _problem;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final forms = await context.profileState.api.listForms();
      if (mounted) setState(() => _forms = forms);
    } catch (e) {
      if (mounted) setState(() => _problem = _error(e));
    }
  }

  Future<void> _upload() async {
    final file = await widget.pick(const ['pdf']);
    if (file == null || !mounted) return;
    setState(() => _busy = true);
    try {
      final form = await context.profileState.api.uploadForm(file.bytes, filename: file.name);
      if (!mounted) return;
      await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => FormScreen(formId: form.id, first: form)));
      await _load();
    } catch (e) {
      if (mounted) _say(context, _error(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final forms = _forms;
    return Scaffold(
      backgroundColor: K.bg,
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.only(bottom: 24),
          children: [
            const ScreenHeader(en: 'Fill a form', hi: 'फ़ॉर्म भरो', mr: 'फॉर्म भरा'),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    app.l(
                      'Upload a blank fillable PDF form (English). Kaabil fills what it knows, asks the rest, '
                          'and adds your documents.',
                      'खाली भरने लायक PDF फ़ॉर्म (अंग्रेज़ी) डालिए। काबिल जो जानता है भरेगा, बाकी पूछेगा।',
                      'रिकामा भरता येणारा PDF फॉर्म (इंग्रजी) टाका. काबिल माहीत असलेले भरेल, बाकी विचारेल.',
                    ),
                    style: K.small,
                  ),
                  const SizedBox(height: 14),
                  FilledButton.icon(
                    key: const Key('upload-form'),
                    icon: _busy
                        ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))
                        : const Icon(Icons.upload_file),
                    label: Text(app.l('Upload a form', 'फ़ॉर्म डालिए', 'फॉर्म टाका')),
                    onPressed: _busy ? null : _upload,
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton.icon(
                    key: const Key('my-documents'),
                    icon: const Icon(Icons.folder_open),
                    label: Text(app.l('My documents', 'मेरे दस्तावेज़', 'माझी कागदपत्रे')),
                    onPressed: () => Navigator.of(context).push(
                      MaterialPageRoute<void>(builder: (_) => DocumentsScreen(pick: widget.pick)),
                    ),
                  ),
                  const SizedBox(height: 20),
                  if (_problem != null) Text(_problem!, style: const TextStyle(color: K.red)),
                  if (forms == null && _problem == null) const Center(child: CircularProgressIndicator()),
                  if (forms != null && forms.isEmpty)
                    Text(app.l('No forms yet.', 'अभी कोई फ़ॉर्म नहीं।', 'अजून फॉर्म नाही.'), style: K.small),
                  for (final f in forms ?? const <FormSummaryData>[])
                    Card(
                      key: Key('form-${f.id}'),
                      child: ListTile(
                        leading: const Icon(Icons.description_outlined),
                        title: Text(f.title),
                        subtitle: Text(_statusText(app, f.status)),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: () async {
                          await Navigator.of(context).push(
                            MaterialPageRoute<void>(builder: (_) => FormScreen(formId: f.id)),
                          );
                          await _load();
                        },
                      ),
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

String _statusText(ProfileState app, FormStatus s) => switch (s) {
      FormStatus.needsAnswers => app.l('Questions to answer', 'सवाल बाकी', 'प्रश्न बाकी'),
      FormStatus.ready => app.l('Ready to make the PDF', 'PDF बनाने को तैयार', 'PDF बनवायला तयार'),
      FormStatus.filled => app.l('Filled', 'भरा हुआ', 'भरलेला'),
    };

/// One form: the questions still to answer (one at a time), then the preview of every box, the
/// documents to attach, and the PDF.
class FormScreen extends StatefulWidget {
  const FormScreen({super.key, required this.formId, this.first, this.recorder, this.open});

  final String formId;
  final FormData? first;
  final Recorder? recorder;

  /// Opens the filled PDF's link; tests pass their own.
  final Future<void> Function(Uri url)? open;

  @override
  State<FormScreen> createState() => _FormScreenState();
}

class _FormScreenState extends State<FormScreen> {
  FormData? _form;
  List<StudentDocumentData> _docs = const [];
  final Set<String> _skipped = {};
  final _answer = TextEditingController();
  bool _busy = false;
  bool _recording = false;
  String? _problem;
  late final VoiceRecorder? _voice = widget.recorder == null ? VoiceRecorder() : null;

  @override
  void initState() {
    super.initState();
    _form = widget.first;
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _answer.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    final api = context.profileState.api;
    try {
      final form = await api.getForm(widget.formId);
      final docs = await api.listDocuments();
      if (mounted) setState(() => (_form = form, _docs = docs));
    } catch (e) {
      if (mounted) setState(() => _problem = _error(e));
    }
  }

  Future<void> _run(Future<FormData> Function() call) async {
    setState(() => (_busy = true, _problem = null));
    try {
      final form = await call();
      if (mounted) setState(() => _form = form);
    } catch (e) {
      if (mounted) setState(() => _problem = _error(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  FormQuestionData? get _question {
    final form = _form;
    if (form == null) return null;
    for (final q in form.missing) {
      if (!_skipped.contains(q.key)) return q;
    }
    return null;
  }

  Future<void> _send(FormQuestionData q, String value) async {
    if (value.trim().isEmpty) return;
    await _run(() => context.profileState.api.editForm(widget.formId, answers: {q.key: value.trim()}));
    if (_problem == null) _answer.clear();
  }

  Future<void> _toggleMic() async {
    if (_recording) {
      final audio = widget.recorder != null ? await widget.recorder!.stop() : await _voice!.stop();
      setState(() => _recording = false);
      if (audio == null || !mounted) return;
      setState(() => _busy = true);
      try {
        final text = await context.profileState.api.hearFormAnswer(audio.bytes, filename: 'answer.${audio.ext}');
        if (mounted) _answer.text = text;
      } catch (e) {
        if (mounted) setState(() => _problem = _error(e));
      } finally {
        if (mounted) setState(() => _busy = false);
      }
      return;
    }
    final ok = widget.recorder != null ? await widget.recorder!.start() : await _voice!.start();
    if (!mounted) return;
    if (!ok) {
      _say(context, context.profileState.l('Microphone is off', 'माइक बंद है', 'माइक बंद आहे'));
      return;
    }
    setState(() => _recording = true);
  }

  Future<void> _editBox(FormFieldData f) async {
    final app = context.profileState;
    Object? picked;
    if (f.isTick) {
      picked = !(f.value == true);
    } else if (f.options.isNotEmpty) {
      picked = await showDialog<String>(
        context: context,
        builder: (_) => SimpleDialog(
          title: Text(f.label),
          children: [
            for (final o in f.options)
              SimpleDialogOption(key: Key('option-$o'), onPressed: () => Navigator.pop(context, o), child: Text(o)),
          ],
        ),
      );
    } else {
      final text = TextEditingController(text: f.value is String ? f.value as String : '');
      picked = await showDialog<String>(
        context: context,
        builder: (_) => AlertDialog(
          title: Text(f.label),
          content: TextField(key: const Key('box-text'), controller: text, autofocus: true),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context), child: Text(app.l('Cancel', 'रहने दो', 'रद्द'))),
            FilledButton(
              key: const Key('box-save'),
              onPressed: () => Navigator.pop(context, text.text),
              child: Text(app.l('Save', 'सहेजो', 'जतन करा')),
            ),
          ],
        ),
      );
    }
    if (picked == null || !mounted) return;
    await _run(() => app.api.editForm(widget.formId, fields: {f.name: picked}));
  }

  Future<void> _toggleDoc(String id, bool on) async {
    final ids = [...?_form?.documentIds];
    on ? ids.add(id) : ids.remove(id);
    await _run(() => context.profileState.api.editForm(widget.formId, documentIds: ids));
  }

  Future<void> _openPdf() async {
    final app = context.profileState;
    try {
      final url = await app.api.formLink(widget.formId);
      if (widget.open != null) {
        await widget.open!(url);
      } else {
        await launchUrl(url, mode: LaunchMode.externalApplication);
      }
    } catch (e) {
      if (mounted) _say(context, _error(e));
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final form = _form;
    if (form == null) {
      return Scaffold(
        backgroundColor: K.bg,
        body: Center(child: _problem == null ? const CircularProgressIndicator() : Text(_problem!)),
      );
    }
    final q = _question;
    return Scaffold(
      backgroundColor: K.bg,
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.only(bottom: 32),
          children: [
            ScreenHeader(en: form.title, hi: form.title, mr: form.title),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (_problem != null)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: Text(_problem!, key: const Key('form-problem'), style: const TextStyle(color: K.red)),
                    ),
                  if (q != null) _questionCard(app, form, q) else ..._preview(app, form),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _questionCard(ProfileState app, FormData form, FormQuestionData q) {
    final left = form.missing.where((m) => !_skipped.contains(m.key)).length;
    return Container(
      key: const Key('question-card'),
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(color: K.surface, borderRadius: BorderRadius.circular(18), border: Border.all(color: K.line)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(app.l('$left left to answer', '$left सवाल बाकी', '$left प्रश्न बाकी'), style: K.small),
          const SizedBox(height: 8),
          Text(q.question, key: const Key('question'), style: K.display(19, height: 1.25)),
          const SizedBox(height: 14),
          if (q.kind == 'choice')
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final c in q.choices)
                  ActionChip(
                    key: Key('choice-$c'),
                    label: Text(c.length <= 3 ? c.toUpperCase() : '${c[0].toUpperCase()}${c.substring(1)}'),
                    onPressed: _busy ? null : () => _send(q, c),
                  ),
              ],
            )
          else
            Row(
              children: [
                Expanded(
                  child: TextField(
                    key: const Key('answer'),
                    controller: _answer,
                    enabled: !_busy,
                    keyboardType: switch (q.kind) {
                      'number' || 'phone' || 'pin' => TextInputType.number,
                      'email' => TextInputType.emailAddress,
                      'date' => TextInputType.datetime,
                      _ => TextInputType.text,
                    },
                    decoration: InputDecoration(hintText: q.kind == 'date' ? 'DD/MM/YYYY' : null),
                    onSubmitted: (v) => _send(q, v),
                  ),
                ),
                const SizedBox(width: 10),
                MicButton(
                  key: const Key('form-mic'),
                  size: 48,
                  recording: _recording,
                  tooltip: app.l('Say it', 'बोलिए', 'बोला'),
                  onPressed: _busy ? null : _toggleMic,
                ),
              ],
            ),
          const SizedBox(height: 14),
          Row(
            children: [
              TextButton(
                key: const Key('skip'),
                onPressed: _busy ? null : () => setState(() => _skipped.add(q.key)),
                child: Text(app.l('Skip, fill by hand', 'छोड़ो, हाथ से भरूँगा', 'वगळा, हाताने भरेन')),
              ),
              const Spacer(),
              if (q.kind != 'choice')
                FilledButton(
                  key: const Key('send-answer'),
                  onPressed: _busy ? null : () => _send(q, _answer.text),
                  child: Text(app.l('Next', 'आगे', 'पुढे')),
                ),
            ],
          ),
        ],
      ),
    );
  }

  List<Widget> _preview(ProfileState app, FormData form) {
    String source(String? s) => switch (s) {
          'profile' => 'from your profile',
          'details' => 'you told Kaabil',
          'you' => 'you changed it',
          'worked_out' => 'worked out',
          _ => 'left blank',
        };
    return [
      Text(
        app.l(
          'Check every box. Tap one to change it.',
          'हर खाना जाँचिए। बदलने के लिए दबाइए।',
          'प्रत्येक रकाना तपासा. बदलण्यासाठी दाबा.',
        ),
        style: K.small,
      ),
      const SizedBox(height: 6),
      Text(
        '${form.filledCount} of ${form.fields.length} boxes filled'
        '${form.matchedBy == 'keywords' ? ' (matched without AI)' : ''}',
        key: const Key('filled-count'),
        style: K.small,
      ),
      const SizedBox(height: 10),
      for (final f in form.fields)
        Card(
          key: Key('box-${f.name}'),
          margin: const EdgeInsets.only(bottom: 6),
          child: ListTile(
            dense: true,
            title: Text(f.label, maxLines: 2, overflow: TextOverflow.ellipsis),
            subtitle: Text(
              f.value == null || f.value == '' ? '—  ${source(null)}' : '${f.shown}  ·  ${source(f.source)}',
              style: TextStyle(color: f.value == null ? K.muted : K.ink),
            ),
            trailing: Icon(f.isTick ? (f.value == true ? Icons.check_box : Icons.check_box_outline_blank) : Icons.edit, size: 20),
            onTap: _busy ? null : () => _editBox(f),
          ),
        ),
      const SizedBox(height: 16),
      Text(app.l('Documents to add', 'साथ में दस्तावेज़', 'सोबत कागदपत्रे'), style: K.display(17)),
      if (_docs.isEmpty)
        Text(
          app.l('No documents yet. Add them in My documents.', 'अभी कोई दस्तावेज़ नहीं।', 'अजून कागदपत्रे नाहीत.'),
          style: K.small,
        ),
      for (final d in _docs)
        CheckboxListTile(
          key: Key('doc-${d.id}'),
          value: form.documentIds.contains(d.id),
          title: Text(d.title),
          subtitle: Text(documentTypes[d.type] ?? d.type),
          onChanged: _busy ? null : (on) => _toggleDoc(d.id, on ?? false),
        ),
      const SizedBox(height: 16),
      FilledButton.icon(
        key: const Key('make-pdf'),
        icon: _busy
            ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))
            : const Icon(Icons.picture_as_pdf),
        label: Text(app.l('Make the PDF', 'PDF बनाओ', 'PDF बनवा')),
        onPressed: _busy ? null : () => _run(() => app.api.fillForm(widget.formId)),
      ),
      if (form.hasPdf) ...[
        const SizedBox(height: 8),
        OutlinedButton.icon(
          key: const Key('open-pdf'),
          icon: const Icon(Icons.open_in_new),
          label: Text(app.l('Open the filled form', 'भरा फ़ॉर्म खोलो', 'भरलेला फॉर्म उघडा')),
          onPressed: _openPdf,
        ),
        const SizedBox(height: 6),
        Text(
          app.l(
            'Read it before you submit: Kaabil can make mistakes. Sign it, and paste a photo if asked.',
            'जमा करने से पहले पढ़िए। हस्ताक्षर कीजिए।',
            'जमा करण्यापूर्वी वाचा. सही करा.',
          ),
          style: K.small,
        ),
      ],
      if (_skipped.isNotEmpty) ...[
        const SizedBox(height: 10),
        TextButton(
          key: const Key('answer-skipped'),
          onPressed: () => setState(_skipped.clear),
          child: Text(app.l('Answer the skipped questions', 'छोड़े सवाल', 'वगळलेले प्रश्न')),
        ),
      ],
    ];
  }
}

/// My documents: upload once (marksheet, income certificate, photo...), attach to any form.
class DocumentsScreen extends StatefulWidget {
  const DocumentsScreen({super.key, this.pick = pickFile});

  final FilePick pick;

  @override
  State<DocumentsScreen> createState() => _DocumentsScreenState();
}

class _DocumentsScreenState extends State<DocumentsScreen> {
  List<StudentDocumentData>? _docs;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final docs = await context.profileState.api.listDocuments();
      if (mounted) setState(() => _docs = docs);
    } catch (e) {
      if (mounted) _say(context, _error(e));
    }
  }

  Future<void> _add() async {
    final app = context.profileState;
    var type = 'marksheet';
    final title = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (dialogContext, setLocal) => AlertDialog(
          title: Text(app.l('Add a document', 'दस्तावेज़ जोड़ो', 'कागदपत्र जोडा')),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButton<String>(
                key: const Key('doc-type'),
                value: type,
                isExpanded: true,
                items: [
                  for (final e in documentTypes.entries) DropdownMenuItem(value: e.key, child: Text(e.value)),
                ],
                onChanged: (v) => setLocal(() => type = v ?? type),
              ),
              TextField(
                key: const Key('doc-title'),
                controller: title,
                decoration: InputDecoration(labelText: app.l('Name it', 'नाम', 'नाव')),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: Text(app.l('Cancel', 'रहने दो', 'रद्द'))),
            FilledButton(
              key: const Key('doc-choose-file'),
              onPressed: () => Navigator.pop(dialogContext, true),
              child: Text(app.l('Choose the file', 'फ़ाइल चुनो', 'फाइल निवडा')),
            ),
          ],
        ),
      ),
    );
    if (ok != true || !mounted) return;
    final file = await widget.pick(const ['pdf', 'jpg', 'jpeg', 'png']);
    if (file == null || !mounted) return;
    setState(() => _busy = true);
    try {
      await app.api.addDocument(
        file.bytes,
        type: type,
        title: title.text.trim().isEmpty ? (documentTypes[type] ?? type) : title.text.trim(),
        filename: file.name,
      );
      await _load();
    } catch (e) {
      if (mounted) _say(context, _error(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _delete(StudentDocumentData d) async {
    try {
      await context.profileState.api.deleteDocument(d.id);
      await _load();
    } catch (e) {
      if (mounted) _say(context, _error(e));
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final docs = _docs;
    return Scaffold(
      backgroundColor: K.bg,
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.only(bottom: 24),
          children: [
            const ScreenHeader(en: 'My documents', hi: 'मेरे दस्तावेज़', mr: 'माझी कागदपत्रे'),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    app.l(
                      'PDF, JPG or PNG, up to 5 MB each. Stored locked; only you can open them.',
                      'PDF, JPG या PNG, 5 MB तक। सिर्फ़ आप खोल सकते हैं।',
                      'PDF, JPG किंवा PNG, 5 MB पर्यंत. फक्त तुम्ही उघडू शकता.',
                    ),
                    style: K.small,
                  ),
                  const SizedBox(height: 12),
                  FilledButton.icon(
                    key: const Key('add-document'),
                    icon: const Icon(Icons.add),
                    label: Text(app.l('Add a document', 'दस्तावेज़ जोड़ो', 'कागदपत्र जोडा')),
                    onPressed: _busy ? null : _add,
                  ),
                  const SizedBox(height: 16),
                  if (docs == null) const Center(child: CircularProgressIndicator()),
                  for (final d in docs ?? const <StudentDocumentData>[])
                    Card(
                      key: Key('document-${d.id}'),
                      child: ListTile(
                        leading: Icon(d.contentType == 'application/pdf' ? Icons.picture_as_pdf : Icons.image_outlined),
                        title: Text(d.title),
                        subtitle: Text('${documentTypes[d.type] ?? d.type} · ${(d.size / 1024).ceil()} KB'),
                        trailing: IconButton(
                          key: Key('delete-${d.id}'),
                          icon: const Icon(Icons.delete_outline),
                          tooltip: app.l('Delete', 'हटाओ', 'काढा'),
                          onPressed: () => _delete(d),
                        ),
                      ),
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
