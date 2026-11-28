import 'dart:convert';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_app/app/theme.dart';
import 'package:kaabil_app/profile/app.dart';
import 'package:kaabil_app/profile/screens/form_screens.dart';
import 'package:kaabil_app/profile/state.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:shared_preferences/shared_preferences.dart';

const _user = {
  'id': '665f1c2ab3e4d5f6a7b8c9d0',
  'role': 'student',
  'name': 'Priya Patil',
  'lang': 'en',
  'phone_last4': '0001',
  'is_minor': false,
};
const _formId = '65f0a1b2c3d4e5f6a7b8c9d0';

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

/// A tiny server: one form whose questions disappear as they are answered.
class _FakeServer {
  final answers = <String, String>{};
  final boxes = <String, Object?>{};
  final docs = <String>[];
  bool filled = false;
  bool scan = false;
  final sent = <String>[];

  Map<String, dynamic> form() {
    Map<String, dynamic> box(String name, String label, String type, String? key, Object? value, String? source) =>
        {
          'name': name,
          'label': label,
          'type': type,
          'options': type == 'checkbox' ? ['Yes'] : [],
          'page': 1,
          'required': false,
          'key': key,
          'value': boxes.containsKey(name) ? boxes[name] : value,
          'source': boxes.containsKey(name) ? 'you' : source,
        };
    final missing = [
      if (!answers.containsKey('father_name'))
        {'key': 'father_name', 'question': "What is your father's full name?", 'kind': 'text', 'choices': [], 'fields': 1},
      if (!answers.containsKey('social_category'))
        {
          'key': 'social_category',
          'question': 'What is your category?',
          'kind': 'choice',
          'choices': ['general', 'sc', 'st', 'obc', 'ews'],
          'fields': 1,
        },
    ];
    return {
      'id': _formId,
      'title': 'PM Scholarship Form',
      'status': filled ? 'filled' : (missing.isEmpty ? 'ready' : 'needs_answers'),
      'created_at': '2026-11-28T10:00:00Z',
      'matched_by': 'ai',
      'fields': [
        box('applicant_name', 'Name of the applicant', 'text', 'full_name', 'Priya Patil', 'profile'),
        box('father', "Father's name", 'text', 'father_name', answers['father_name'], 'details'),
        box('declaration', 'I declare the above is true', 'checkbox', null, null, null),
      ],
      'missing': missing,
      'document_ids': docs,
      'has_pdf': filled,
    };
  }

  Future<http.Response> handle(http.Request req) async {
    final path = req.url.path;
    sent.add('${req.method} $path');
    if (path == '/auth/verify') {
      return _json({'access_token': 'T', 'expires_at': '2026-11-29T10:00:00Z', 'user': _user, 'is_new': false});
    }
    if (path == '/forms' && req.method == 'GET') return _json([]);
    if (path == '/forms' && req.method == 'POST') {
      if (scan) {
        return _json({
          'error': {'code': 'form_not_fillable', 'message': 'This PDF has no boxes to fill.'},
        }, 422);
      }
      return _json(form(), 201);
    }
    if (path == '/forms/$_formId' && req.method == 'GET') return _json(form());
    if (path == '/forms/$_formId' && req.method == 'PATCH') {
      final body = jsonDecode(req.body) as Map<String, dynamic>;
      (body['answers'] as Map<String, dynamic>? ?? {}).forEach((k, v) => answers[k] = '$v');
      (body['fields'] as Map<String, dynamic>? ?? {}).forEach((k, v) => boxes[k] = v);
      if (body['document_ids'] != null) {
        docs
          ..clear()
          ..addAll((body['document_ids'] as List).map((e) => '$e'));
      }
      filled = false;
      return _json(form());
    }
    if (path == '/forms/$_formId/fill') {
      filled = true;
      return _json(form());
    }
    if (path == '/forms/$_formId/link') return _json({'url': 'http://srv/forms/download/abc', 'expires_in': 300});
    if (path == '/documents') {
      return _json([
        {'id': 'd1', 'type': 'marksheet', 'title': 'Class 12 marksheet', 'content_type': 'image/png', 'size': 2048},
      ]);
    }
    return _json({
      'error': {'code': 'not_found', 'message': 'no'},
    }, 404);
  }
}

Future<ProfileState> _state(_FakeServer server) async {
  SharedPreferences.setMockInitialValues({});
  final state = ProfileState(
    await SharedPreferences.getInstance(),
    api: KaabilApi(baseUrl: 'http://srv', client: MockClient(server.handle)),
  );
  await state.setLang('en');
  await state.login('+919800000001');
  return state;
}

Future<void> _show(WidgetTester tester, ProfileState state, Widget screen) async {
  tester.view.physicalSize = const Size(600, 2400);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(ProfileScope(state: state, child: MaterialApp(home: screen)));
  await tester.pumpAndSettle();
}

Future<({String name, List<int> bytes})?> _pickPdf(List<String> _) async => (name: 'PM_Form.pdf', bytes: [37, 80, 68, 70]);

void main() {
  setUp(() => useWebFonts = false);

  testWidgets('uploading a form opens its first question', (tester) async {
    final server = _FakeServer();
    await _show(tester, await _state(server), const FormsScreen(pick: _pickPdf));
    await tester.tap(find.byKey(const Key('upload-form')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('question-card')), findsOneWidget);
    expect(find.text("What is your father's full name?"), findsOneWidget);
  });

  testWidgets('a scan is refused with the server message', (tester) async {
    final server = _FakeServer()..scan = true;
    await _show(tester, await _state(server), const FormsScreen(pick: _pickPdf));
    await tester.tap(find.byKey(const Key('upload-form')));
    await tester.pumpAndSettle();
    expect(find.text('This PDF has no boxes to fill.'), findsOneWidget);
    expect(find.byKey(const Key('question-card')), findsNothing);
  });

  testWidgets('answer, check the preview, add a document, make and open the PDF', (tester) async {
    final server = _FakeServer();
    Uri? opened;
    await _show(
      tester,
      await _state(server),
      FormScreen(formId: _formId, open: (url) async => opened = url),
    );

    await tester.enterText(find.byKey(const Key('answer')), 'Ramesh Patil');
    await tester.tap(find.byKey(const Key('send-answer')));
    await tester.pumpAndSettle();
    expect(server.answers['father_name'], 'Ramesh Patil');

    expect(find.text('What is your category?'), findsOneWidget);
    await tester.tap(find.byKey(const Key('choice-obc')));
    await tester.pumpAndSettle();
    expect(server.answers['social_category'], 'obc');

    // The preview: every box with its value and where it came from.
    expect(find.byKey(const Key('question-card')), findsNothing);
    expect(find.textContaining('Priya Patil  ·  from your profile'), findsOneWidget);
    expect(find.textContaining('Ramesh Patil  ·  you told Kaabil'), findsOneWidget);
    await tester.tap(find.byKey(const Key('box-declaration')));
    await tester.pumpAndSettle();
    expect(server.boxes['declaration'], true);

    await tester.tap(find.byKey(const Key('doc-d1')));
    await tester.pumpAndSettle();
    expect(server.docs, ['d1']);

    expect(find.byKey(const Key('open-pdf')), findsNothing);
    await tester.tap(find.byKey(const Key('make-pdf')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-pdf')));
    await tester.pumpAndSettle();
    expect(opened.toString(), 'http://srv/forms/download/abc');
  });

  testWidgets('a skipped question can be answered later', (tester) async {
    final server = _FakeServer();
    await _show(tester, await _state(server), const FormScreen(formId: _formId));
    await tester.tap(find.byKey(const Key('skip')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('skip')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('make-pdf')), findsOneWidget);
    await tester.tap(find.byKey(const Key('answer-skipped')));
    await tester.pumpAndSettle();
    expect(find.text("What is your father's full name?"), findsOneWidget);
  });
}
