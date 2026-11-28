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

/// A 1x1 PNG, so the mentor's photo view has a real image to show.
final _png = base64Decode(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
);

Map<String, dynamic> _user(String role) => {
  'id': '665f1c2ab3e4d5f6a7b8c9d0',
  'role': role,
  'name': role == 'mentor' ? 'Meena' : 'Rahul',
  'lang': 'en',
  'phone_last4': '0001',
  'is_minor': true,
  'school_class': {'name': 'B.Com 2', 'institution': 'Satara College'},
};

Map<String, dynamic> _mission(String? status) => {
  'id': 'water_tank_check',
  'title': 'Check the village water tank',
  'why': 'Helps the panchayat plan repairs before summer.',
  'steps': ['Go with an adult', 'Look for leaks', 'Take one clear photo'],
  'skill': 'Field survey',
  'pay': {'student': 70, 'mentor': 10, 'kaabil': 20},
  'funded_by': 'CSR partner (demo)',
  'minutes': 45,
  'task_id': status == null ? null : 't1',
  'status': status,
  'mentor_note': null,
  'submitted_at': null,
};

class _FakeServer {
  _FakeServer(this.role);

  final String role;
  final requests = <String>[];
  String? status;
  bool waiting = true;
  bool interested = false;
  Object? lastBody;

  Future<http.Response> handle(http.Request req) async {
    requests.add('${req.method} ${req.url.path}');
    if (req.body.isNotEmpty) lastBody = jsonDecode(req.body);
    switch ((req.method, req.url.path)) {
      case ('GET', '/jobs'):
        return _json([{
          'id': 'shop1', 'details': {'role':'Shop helper','shop':'Gupta Kirana','village':'Rampur',
          'days':'Mon-Sat','hours':'4-8 pm','openings':1,'pay':6000,'period':'month'}, 'interested':interested,
        }]);
      case ('POST', '/jobs/shop1/interest'):
        interested = true;
        return http.Response('',204);
      case ('POST', '/auth/verify'):
        return _json({'access_token': 'T', 'expires_at': '2026-11-22T10:00:00Z', 'user': _user(role), 'is_new': false});
      case ('GET', '/missions'):
        return _json({
          'has_mentor': true,
          'earnings': {'approved': 1, 'owed': 0, 'held_for_guardian': 70},
          'missions': [_mission(status)],
        });
      case ('POST', '/missions/water_tank_check/accept'):
        status = 'accepted';
        return _json(_mission(status));
      case ('GET', '/cohorts/mine'):
      case ('GET', '/conversations'):
        return _json([]);
      case ('GET', '/mentor/missions'):
        return _json([
          if (waiting)
            {
              'task_id': 't1',
              'student_id': 's1',
              'student_name': 'Rahul',
              'cohort_name': 'Sarkari naukri study group',
              'mission_id': 'water_tank_check',
              'title': 'Check the village water tank',
              'photo_shows': 'A village water tank or its outlet taps, outdoors.',
              'pay': {'student': 70, 'mentor': 10, 'kaabil': 20},
              'submitted_at': '2026-11-25T10:30:00Z',
              'attempts': 1,
              'check': {
                'shows_task': 'met',
                'what_it_shows': 'A concrete water tank',
                'faces_present': false,
                'ai_checked': true,
                'reused': false,
                'gps': 'present',
                'lat': 18.52,
                'lng': 73.8583,
                'taken_at': '2026-11-25T10:00:00+05:30',
                'time': 'met',
                'camera': 'samsung SM-A155F',
                'content_credentials': false,
                'looks_ai_made': 'no',
                'ai_clues': '',
                'ai_generated': 'no_signs',
                'place': 'met',
                'place_from': 'photo',
                'site_village': 'Limb',
                'site_distance_m': 12,
                'site_radius_m': 25,
                'site_approximate': false,
                'look': 'fine',
                'summary': 'Looks fine',
              },
              'flags': <String>[],
            },
        ]);
      case ('GET', '/missions/tasks/t1/photo'):
        return http.Response.bytes(_png, 200, headers: {'content-type': 'image/png'});
      case ('POST', '/mentor/missions/t1/decide'):
        waiting = false;
        return _json({'task_id': 't1', 'status': 'approved', 'student_rupees': 70, 'mentor_rupees': 10});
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

  testWidgets('a student finds a confirmed employer vacancy in Village Missions', (tester) async {
    tester.view.physicalSize = const Size(480, 1600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = _FakeServer('student');
    final state = await _state(server);
    await state.login('+919800000001');
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('missions')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Available jobs'));
    await tester.pumpAndSettle();
    expect(find.text('₹6000 / month'), findsOneWidget);
    await tester.tap(find.text("I'm interested"));
    await tester.pumpAndSettle();
    expect(server.interested, isTrue);
    expect(find.text('Interest recorded'),findsOneWidget);
  });

  testWidgets('a student opens Village Missions, sees the money split and takes one on', (tester) async {
    tester.view.physicalSize = const Size(480, 1600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = _FakeServer('student');
    final state = await _state(server);
    await state.login('+919800000001');
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('missions')));
    await tester.pumpAndSettle();
    expect(find.text('₹70'), findsWidgets);
    expect(find.byKey(const Key('held-for-guardian')), findsOneWidget);
    expect(find.byKey(const Key('mission-status-open')), findsOneWidget);

    await tester.tap(find.byKey(const Key('mission-water_tank_check')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('pay-split')), findsOneWidget);
    expect(find.text('Look for leaks'), findsOneWidget);
    await tester.tap(find.byKey(const Key('accept-mission')));
    await tester.pumpAndSettle();
    expect(server.requests, contains('POST /missions/water_tank_check/accept'));
    expect(find.byKey(const Key('mission-status-accepted')), findsOneWidget);
    expect(find.byKey(const Key('pick-photo')), findsOneWidget, reason: 'next step: send the photo');
  });

  testWidgets('a mentor sees the photo and the Proof Checker advice, then approves', (tester) async {
    tester.view.physicalSize = const Size(480, 1800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = _FakeServer('mentor');
    final state = await _state(server);
    await state.login('+919800020004');
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('mentor-jobs')), findsOneWidget);
    expect(find.byKey(const Key('mentor-modules')), findsOneWidget);
    await tester.tap(find.byKey(const Key('mentor-missions')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('sign-t1')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('mission-photo')), findsOneWidget);
    expect(find.text('Nothing unusual found'), findsOneWidget);
    expect(find.descendant(of: find.byKey(const Key('proof-summary')), matching: find.text('Looks fine')),
        findsOneWidget);
    expect(find.text('Place: at Limb, 12 m away (within 25 m)'), findsOneWidget);
    expect(find.textContaining('18.5200, 73.8583'), findsOneWidget);
    expect(find.byKey(const Key('ai-verdict-no_signs')), findsOneWidget);
    expect(find.textContaining('samsung SM-A155F'), findsOneWidget);

    await tester.tap(find.byKey(const Key('approve-mission')));
    await tester.pumpAndSettle();
    expect(server.lastBody, {'decision': 'approve'});
    expect(find.byKey(const Key('sign-t1')), findsNothing, reason: 'back on the list, nothing left to sign');
  });
}
