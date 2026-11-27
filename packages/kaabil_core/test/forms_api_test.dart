import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:test/test.dart';

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

const _form = {
  'id': '65f0a1b2c3d4e5f6a7b8c9d0',
  'title': 'PM Scholarship Form',
  'status': 'needs_answers',
  'created_at': '2026-11-28T10:00:00Z',
  'matched_by': 'ai',
  'fields': [
    {
      'name': 'applicant_name',
      'label': 'Name of the applicant',
      'type': 'text',
      'options': [],
      'page': 1,
      'required': true,
      'key': 'full_name',
      'value': 'Priya Patil',
      'source': 'profile',
    },
    {
      'name': 'declaration',
      'label': 'I declare',
      'type': 'checkbox',
      'options': ['Yes'],
      'page': 2,
      'required': false,
      'key': null,
      'value': true,
      'source': 'you',
    },
    {
      'name': 'office_use',
      'label': 'For office use',
      'type': 'text',
      'options': [],
      'page': 2,
      'required': false,
      'key': null,
      'value': null,
      'source': null,
    },
  ],
  'missing': [
    {'key': 'father_name', 'question': "What is your father's full name?", 'kind': 'text', 'choices': [], 'fields': 1},
  ],
  'document_ids': [],
  'has_pdf': false,
};

void main() {
  test('a form reads its boxes, values and questions', () {
    final form = FormData.fromJson(_form);
    expect(form.status, FormStatus.needsAnswers);
    expect(form.fields.first.value, 'Priya Patil');
    expect(form.fields[1].isTick, isTrue);
    expect(form.fields[1].shown, 'Ticked');
    expect(form.fields[2].value, isNull);
    expect(form.filledCount, 2);
    expect(form.missing.single.key, 'father_name');
  });

  test('editForm sends only what changed', () async {
    late http.Request sent;
    final api = KaabilApi(
      baseUrl: 'http://srv',
      token: 'T',
      client: MockClient((req) async {
        sent = req;
        return _json(_form);
      }),
    );
    await api.editForm('f1', answers: {'father_name': 'Ramesh Patil'}, fields: {'office_use': null});
    expect(sent.method, 'PATCH');
    expect(sent.url.path, '/forms/f1');
    expect(jsonDecode(sent.body), {
      'answers': {'father_name': 'Ramesh Patil'},
      'fields': {'office_use': null},
    });
  });

  test('a scan comes back as a clear error', () async {
    final api = KaabilApi(
      baseUrl: 'http://srv',
      token: 'T',
      client: MockClient((req) async => _json({
            'error': {'code': 'form_not_fillable', 'message': 'This PDF has no boxes to fill.'}
          }, 422)),
    );
    expect(
      () => api.uploadForm([1, 2, 3]),
      throwsA(isA<ApiException>().having((e) => e.code, 'code', 'form_not_fillable')),
    );
  });

  test('formLink returns the signed URL', () async {
    final api = KaabilApi(
      baseUrl: 'http://srv',
      token: 'T',
      client: MockClient((req) async => _json({'url': 'http://srv/forms/download/abc', 'expires_in': 300})),
    );
    expect((await api.formLink('f1')).toString(), 'http://srv/forms/download/abc');
  });
}
