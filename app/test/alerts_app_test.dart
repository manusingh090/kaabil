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

Map<String, dynamic> _alert(String id, String kind, String text, Map<String, dynamic>? target, {bool read = false}) => {
  'id': id,
  'kind': kind,
  'channel': 'in_app',
  'text_key': 'x',
  'values': <String, dynamic>{},
  'text': text,
  'target': target,
  'status': read ? 'read' : 'sent',
  'created_at': '2026-11-28T04:00:00Z',
  'read_at': read ? '2026-11-28T05:00:00Z' : null,
};

const _missionAlert = '665f1c2ab3e4d5f6a7b8c9d2';
const _deadlineAlert = '665f1c2ab3e4d5f6a7b8c9d1';

class _FakeServer {
  final requests = <String>[];
  final read = <String>{};

  Future<http.Response> handle(http.Request req) async {
    requests.add('${req.method} ${req.url.path}${req.url.query.isEmpty ? '' : '?${req.url.query}'}');
    switch ((req.method, req.url.path)) {
      case ('POST', '/auth/verify'):
        return _json({
          'access_token': 'T',
          'expires_at': '2026-11-29T10:00:00Z',
          'user': {
            'id': '665f1c2ab3e4d5f6a7b8c9d0',
            'role': 'student',
            'name': 'Rahul',
            'lang': 'en',
            'phone_last4': '0001',
          },
          'is_new': false,
        });
      case ('GET', '/notifications/unread-count'):
        return _json({'count': 2 - read.length});
      case ('GET', '/notifications'):
        return _json({
          'items': [
            _alert(
              _missionAlert,
              'mission',
              'New Village Mission in your area: Check the village water tank. It pays ₹70.',
              {'screen': 'mission', 'id': 'water_tank_check'},
              read: read.contains(_missionAlert),
            ),
            _alert(_deadlineAlert, 'deadline', 'PM-USP closes in 3 days, on 30/11/2026. Apply before then.', {
              'screen': 'scheme',
              'id': 'pm_usp_csss',
            }),
            _alert('665f1c2ab3e4d5f6a7b8c9cf', 'cohort_join', 'You are now in Satara crew.', null, read: true),
          ],
          'next_before': null,
        });
      case ('POST', '/notifications/665f1c2ab3e4d5f6a7b8c9d2/read'):
        read.add(_missionAlert);
        return _json(
          _alert(
            _missionAlert,
            'mission',
            'New Village Mission in your area: Check the village water tank. It pays ₹70.',
            {'screen': 'mission', 'id': 'water_tank_check'},
            read: true,
          ),
        );
      case ('GET', '/missions'):
        return _json({
          'in_class': true,
          'earnings': {'approved': 0, 'owed': 0, 'held_for_guardian': 0},
          'missions': [
            {
              'id': 'water_tank_check',
              'title': 'Check the village water tank',
              'why': 'Helps the panchayat plan repairs before summer.',
              'steps': ['Go with an adult', 'Look for leaks'],
              'skill': 'Field survey',
              'pay': {'student': 70, 'teacher': 10, 'kaabil': 20},
              'funded_by': 'CSR partner (demo)',
              'minutes': 45,
              'task_id': null,
              'status': null,
              'teacher_note': null,
              'submitted_at': null,
            },
          ],
        });
    }
    return _json({
      'error': {'code': 'not_found', 'message': 'no'},
    }, 404);
  }
}

void main() {
  setUp(() => useWebFonts = false);

  testWidgets('the bell counts unread alerts and a tap opens the mission', (tester) async {
    tester.view.physicalSize = const Size(480, 1600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = _FakeServer();
    SharedPreferences.setMockInitialValues({});
    final state = ProfileState(
      await SharedPreferences.getInstance(),
      api: KaabilApi(baseUrl: 'http://srv', client: MockClient(server.handle)),
    );
    await state.setLang('en');
    await state.restore();
    await state.login('+919800000001');
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();

    expect(find.descendant(of: find.byKey(const Key('alert-count')), matching: find.text('2')), findsOneWidget);
    await tester.tap(find.byKey(const Key('alert-bell')));
    await tester.pumpAndSettle();
    expect(server.requests, contains('GET /notifications?limit=20&lang=en'));
    expect(find.textContaining('PM-USP closes in 3 days'), findsOneWidget);
    expect(find.byKey(const Key('unread-$_missionAlert')), findsOneWidget);
    expect(find.byKey(const Key('unread-665f1c2ab3e4d5f6a7b8c9cf')), findsNothing, reason: 'already read');

    await tester.tap(find.byKey(const Key('alert-$_missionAlert')));
    await tester.pumpAndSettle();
    expect(server.requests, contains('POST /notifications/$_missionAlert/read?lang=en'));
    expect(find.byKey(const Key('accept-mission')), findsOneWidget, reason: 'the mission screen opened');

    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('unread-$_missionAlert')), findsNothing);
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.descendant(of: find.byKey(const Key('alert-count')), matching: find.text('1')), findsOneWidget);
  });
}
