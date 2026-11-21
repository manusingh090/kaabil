import 'dart:convert';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_app/app/theme.dart';
import 'package:kaabil_app/profile/app.dart';
import 'package:kaabil_app/profile/state.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:shared_preferences/shared_preferences.dart';

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

Map<String, dynamic> _user(String role, {bool inClass = false}) => {
  'id': '665f1c2ab3e4d5f6a7b8c9d0',
  'role': role,
  'name': role == 'teacher' ? 'Sunita' : 'Rahul',
  'lang': 'en',
  'phone_last4': '0001',
  'is_minor': true,
  if (inClass) 'school_class': {'name': 'B.Com 2', 'institution': 'Satara College'},
};

Map<String, dynamic> _studentRow() => {
  'student_id': 's1',
  'name': 'Rahul',
  'phone_last4': '0001',
  'class_id': 'c1',
  'class_name': 'B.Com 2',
  'studies': <String, dynamic>{},
  'studies_label': 'B.Com, year 2',
  'place': 'Satara, Maharashtra',
  'know_me': 'waiting_teacher',
  'path_count': 7,
  'top_paths': ['Accountant (Tally + GST)'],
  'money': {'eligible': 1, 'not_sure': 2, 'not_eligible': 1},
  'open_alerts': 1,
  'signed_up_at': '2026-11-20T10:00:00Z',
};

/// A fake server for the teacher view and for a student joining a class.
class _FakeServer {
  _FakeServer(this.role);

  final String role;
  final requests = <String>[];
  final classes = <Map<String, dynamic>>[];
  bool waiting = true;
  bool alertOpen = true;
  bool joined = false;
  Object? lastBody;

  Future<http.Response> handle(http.Request req) async {
    requests.add('${req.method} ${req.url.path}');
    if (req.body.isNotEmpty) lastBody = jsonDecode(req.body);
    switch ((req.method, req.url.path)) {
      case ('POST', '/auth/verify'):
        return _json({'access_token': 'T', 'expires_at': '2026-11-22T10:00:00Z', 'user': _user(role), 'is_new': false});
      case ('GET', '/teacher/classes'):
        return _json(classes);
      case ('POST', '/teacher/classes'):
        final body = lastBody! as Map;
        final made = {
          'id': 'c1',
          'name': body['name'],
          'institution': body['institution'],
          'join_code': 'AB23CD',
          'student_count': 0,
        };
        classes.add(made);
        return _json(made, 201);
      case ('GET', '/teacher/profiles'):
        return _json([
          if (waiting)
            {
              'student_id': 's1',
              'name': 'Rahul',
              'class_name': 'B.Com 2',
              'fields': {
                'skills': ['phone repair'],
                'daily_life': 'Helps on the farm',
              },
              'studies': <String, dynamic>{},
              'status': 'waiting_teacher',
              'card': {
                'first_name': 'Rahul',
                'studies': 'B.Com, year 2',
                'strengths': ['phone repair'],
                'interests': <String>[],
                'goals': <String>[],
              },
              'updated_at': '2026-11-21T10:00:00Z',
            },
        ]);
      case ('POST', '/teacher/profiles/s1/verify'):
        waiting = false;
        return _json({
          'student_id': 's1',
          'name': 'Rahul',
          'class_name': 'B.Com 2',
          'fields': <String, dynamic>{},
          'studies': <String, dynamic>{},
          'status': (lastBody! as Map)['decision'] == 'verify' ? 'verified' : 'changes_requested',
          'card': null,
          'updated_at': '2026-11-21T10:00:00Z',
        });
      case ('GET', '/teacher/alerts'):
        return _json([
          if (alertOpen)
            {
              'id': 'a1',
              'kind': 'distress',
              'student_id': 's1',
              'student_name': 'Rahul',
              'detail': 'Please check on this student.',
              'created_at': '2026-11-21T10:00:00Z',
            },
        ]);
      case ('POST', '/teacher/alerts/a1/close'):
        alertOpen = false;
        return _json({
          'id': 'a1',
          'kind': 'distress',
          'student_id': 's1',
          'student_name': 'Rahul',
          'detail': 'Please check on this student.',
          'created_at': '2026-11-21T10:00:00Z',
        });
      case ('GET', '/teacher/students'):
        return _json([if (classes.isNotEmpty) _studentRow()]);
      case ('GET', '/teacher/students/s1'):
        return _json({
          ..._studentRow(),
          'fields': {
            'skills': ['phone repair'],
            'daily_life': 'Helps on the farm',
          },
          'paths': [
            {'career_id': 'accountant', 'title': 'Accountant (Tally + GST)', 'fit': 'strong'},
          ],
          'schemes': [
            {'scheme_id': 'pm_usp_csss', 'short_name': 'Central Sector Scholarship', 'status': 'not_eligible'},
          ],
          'alerts': [],
        });
      case ('POST', '/me/class'):
        if ((lastBody! as Map)['join_code'] != 'AB23CD') {
          return _json({
            'error': {'code': 'class_not_found', 'message': 'No class has this code.'},
          }, 404);
        }
        joined = true;
        return _json(_user('student', inClass: true));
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
  await state.restore();
  return state;
}

void main() {
  setUp(() => useWebFonts = false);

  testWidgets('a teacher makes a class, verifies a profile and closes an alert', (tester) async {
    tester.view.physicalSize = const Size(480, 1600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = _FakeServer('teacher');
    final state = await _state(server);
    await state.login('+919000100001');
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();
    expect(find.text('Namaste, Sunita'), findsOneWidget);
    expect(find.byKey(const Key('know-me')), findsNothing, reason: 'teachers see the teacher view');

    await tester.tap(find.byKey(const Key('make-class')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('class-name')), 'B.Com 2');
    await tester.enterText(find.byKey(const Key('class-institution')), 'Satara College');
    await tester.tap(find.byKey(const Key('class-save')));
    await tester.pumpAndSettle();
    expect(find.text('AB23CD'), findsOneWidget, reason: 'the Class tab opens with the new code');

    await tester.tap(find.byKey(const Key('tab-home')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('check-s1')));
    await tester.pumpAndSettle();
    expect(find.text('Helps on the farm'), findsOneWidget);
    await tester.tap(find.byKey(const Key('verify')));
    await tester.pumpAndSettle();
    expect(server.requests, contains('POST /teacher/profiles/s1/verify'));
    expect(find.byKey(const Key('check-s1')), findsNothing);

    await tester.tap(find.byKey(const Key('close-a1')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('alert-a1')), findsNothing);
  });

  testWidgets('asking for changes sends the note', (tester) async {
    tester.view.physicalSize = const Size(480, 1600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = _FakeServer('teacher');
    final state = await _state(server);
    await state.login('+919000100001');
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('check-s1')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('ask-changes')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('note')), 'Add your tailoring work');
    await tester.pump();
    await tester.tap(find.byKey(const Key('send-note')));
    await tester.pumpAndSettle();
    expect(server.lastBody, {'decision': 'request_changes', 'note': 'Add your tailoring work'});
  });

  testWidgets('a student joins a class with the code on Home', (tester) async {
    tester.view.physicalSize = const Size(480, 1600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = _FakeServer('student');
    final state = await _state(server);
    await state.login('+919800000001');
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('join-class')), findsOneWidget);

    await tester.enterText(find.byKey(const Key('join-code-input')), 'zz99zz');
    await tester.tap(find.byKey(const Key('join')));
    await tester.pumpAndSettle();
    expect(find.text('No class has this code. Check it with your teacher.'), findsOneWidget);

    await tester.enterText(find.byKey(const Key('join-code-input')), 'ab23cd');
    await tester.tap(find.byKey(const Key('join')));
    await tester.pumpAndSettle();
    expect(server.joined, isTrue);
    expect(find.byKey(const Key('join-class')), findsNothing);
    expect(find.text('Class: B.Com 2, Satara College'), findsOneWidget);
  });

  testWidgets('the Students tab lists the class and opens a student', (tester) async {
    tester.view.physicalSize = const Size(480, 1600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = _FakeServer('teacher')
      ..classes.add({
        'id': 'c1',
        'name': 'B.Com 2',
        'institution': 'Satara College',
        'join_code': 'AB23CD',
        'student_count': 1,
      });
    final state = await _state(server);
    await state.login('+919000100001');
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();
    expect(find.text('B.Com 2'), findsOneWidget, reason: 'the class name is in the header');

    await tester.tap(find.byKey(const Key('tab-students')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('student-s1')), findsOneWidget);
    expect(find.text('B.Com, year 2 · Satara, Maharashtra · B.Com 2'), findsOneWidget);
    expect(find.text('Waiting for your check'), findsOneWidget);
    expect(find.text('7 paths'), findsOneWidget);
    expect(find.text('1 eligible · 2 maybe'), findsOneWidget);
    expect(find.byKey(const Key('student-alerts-s1')), findsOneWidget);

    await tester.tap(find.byKey(const Key('student-s1')));
    await tester.pumpAndSettle();
    expect(find.text('Helps on the farm'), findsOneWidget);
    expect(find.text('Accountant (Tally + GST)'), findsOneWidget);
    expect(find.text('Central Sector Scholarship'), findsOneWidget);
    expect(find.text('Not eligible'), findsOneWidget);
    expect(find.textContaining('Reasons stay with the student'), findsOneWidget);
    expect(find.byKey(const Key('open-check')), findsOneWidget, reason: 'the profile waits for the check');
    await tester.tap(find.byKey(const Key('open-check')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('verify')), findsOneWidget);
  });
}
