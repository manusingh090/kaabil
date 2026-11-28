import 'dart:convert';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_app/app/theme.dart';
import 'dart:typed_data';

import 'package:image_picker/image_picker.dart';
import 'package:kaabil_app/profile/app.dart';
import 'package:kaabil_app/profile/location.dart';
import 'package:kaabil_app/profile/screens/hires_screen.dart';
import 'package:kaabil_app/profile/screens/mission_screens.dart';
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

Map<String, dynamic> _hire(String status) => {
  'id': 'h1',
  'job_id': 'shop1',
  'role': 'Shop helper',
  'status': status,
  'first_name': 'Rahul',
  'studies': 'B.Com, year 2',
  'place': 'Satara, Maharashtra',
  'skills': ['Accounts', 'Talking to customers'],
  'phone': status == 'interested' || status == 'declined' ? null : '+919800000001',
  'attempts': status == 'interested' || status == 'accepted' ? 0 : 1,
  'check': status == 'interested' || status == 'accepted'
      ? null
      : {'shows_task': 'met', 'what_it_shows': 'A tidy shop counter', 'look': 'fine', 'summary': 'Looks fine'},
  'flags': <String>[],
  'employer_note': null,
};

class _FakeLocator implements Locator {
  @override
  Future<Spot?> locate() async => null;

  @override
  Future<Fix?> fix() async => (lat: 18.52, lon: 73.86, accuracyM: 12.0);
}

Future<void> _show(WidgetTester tester, ProfileState state, Widget screen) async {
  tester.view.physicalSize = const Size(600, 2400);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(ProfileScope(state: state, child: MaterialApp(home: screen)));
  await tester.pumpAndSettle();
}

class _FakeServer {
  _FakeServer(this.role);

  final String role;
  final requests = <String>[];
  String? status;
  bool waiting = true;
  bool interested = false;
  String? hireStatus;
  String hireSide = 'interested';
  String? proofBody;
  Object? lastBody;

  Future<http.Response> handle(http.Request req) async {
    requests.add('${req.method} ${req.url.path}');
    if (req.headers['content-type']?.startsWith('application/json') == true && req.body.isNotEmpty) {
      lastBody = jsonDecode(req.body);
    }
    switch ((req.method, req.url.path)) {
      case ('GET', '/jobs'):
        return _json([
          {
            'id': 'shop1',
            'details': {
              'role': 'Shop helper',
              'shop': 'Gupta Kirana',
              'village': 'Rampur',
              'days': 'Mon-Sat',
              'hours': '4-8 pm',
              'openings': 1,
              'pay': 6000,
              'period': 'month',
            },
            'interested': interested,
            'hire_id': hireStatus == null ? null : 'h1',
            'hire_status': hireStatus,
            'employer_name': hireStatus == 'accepted' ? 'Gupta Kirana' : null,
            'employer_phone': hireStatus == 'accepted' ? '+919800000040' : null,
          },
        ]);
      case ('POST', '/jobs/shop1/interest'):
        interested = true;
        hireStatus = 'interested';
        return http.Response('', 204);
      case ('POST', '/jobs/shop1/proof'):
        proofBody = utf8.decode(req.bodyBytes, allowMalformed: true);
        hireStatus = 'proof_sent';
        return _json({'hire_id': 'h1', 'status': 'proof_sent'});
      case ('GET', '/employer/hires'):
        return _json([_hire(hireSide)]);
      case ('POST', '/employer/hires/h1/decide'):
        hireSide = (lastBody as Map)['decision'] == 'accept' ? 'accepted' : 'declined';
        return _json(_hire(hireSide));
      case ('POST', '/employer/hires/h1/confirm'):
        hireSide = (lastBody as Map)['decision'] == 'confirm' ? 'confirmed' : 'redo';
        return _json(_hire(hireSide));
      case ('GET', '/hires/h1/photo'):
        return http.Response.bytes(_png, 200, headers: {'content-type': 'image/png'});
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
      case ('GET', '/mentor/mentees'):
        return _json([
          {
            'id': 's1',
            'name': 'Rohit Kale',
            'phone': '+919000000002',
            'studies': 'B.A., year 3',
            'place': 'Satara, Maharashtra',
            'via': 'group',
            'cohorts': ['Sarkari naukri study group'],
            'has_card': true,
            'to_sign': 1,
          },
          {'id': 's2', 'name': 'Neha Salunkhe', 'via': 'group', 'cohorts': ['Sarkari naukri study group']},
        ]);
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

  testWidgets('Village Missions lists employer jobs: interest, accept, then a photo of the work', (tester) async {
    final server = _FakeServer('student');
    final state = await _state(server);
    await state.login('+919800000001');
    final screen = MissionsScreen(
      locator: _FakeLocator(),
      pick: (_) async => XFile.fromData(Uint8List.fromList(_png), name: 'work.png'),
    );
    await _show(tester, state, screen);
    expect(find.text('₹6000/month'), findsOneWidget);
    expect(find.byKey(const Key('pay-split')), findsNothing, reason: 'no CSR missions for students');
    expect(server.requests, isNot(contains('GET /missions')));

    await tester.tap(find.byKey(const Key('interest-shop1')));
    await tester.pumpAndSettle();
    expect(server.interested, isTrue);
    expect(find.text('Waiting for the employer'), findsOneWidget);
    expect(find.byKey(const Key('proof-camera-shop1')), findsNothing, reason: 'no photo before the employer accepts');

    server.hireStatus = 'accepted';
    await _show(tester, state, MissionsScreen(key: UniqueKey(), locator: _FakeLocator(), pick: screen.pick));
    expect(find.textContaining('+919800000040'), findsOneWidget, reason: "the employer's number after accept");
    await tester.tap(find.byKey(const Key('proof-gallery-shop1')));
    await tester.pumpAndSettle();
    expect(server.proofBody, allOf(contains('name="photo"'), contains('name="lat"'), contains('18.52')));
    expect(find.text('Photo sent: waiting'), findsOneWidget);
  });

  testWidgets('the employer sees the student, accepts, and confirms the work', (tester) async {
    final server = _FakeServer('student');
    final state = await _state(server);
    await state.login('+919800000040');
    await _show(tester, state, const HiresScreen(jobId: 'shop1', title: 'Shop helper'));
    expect(find.text('Rahul'), findsOneWidget);
    expect(find.text('B.Com, year 2 · Satara, Maharashtra'), findsOneWidget);
    expect(find.text('Accounts'), findsOneWidget);
    expect(find.byKey(const Key('call-student-h1')), findsNothing, reason: 'no number before Accept');
    await tester.tap(find.byKey(const Key('accept-h1')));
    await tester.pumpAndSettle();
    expect(server.lastBody, {'decision': 'accept'});
    expect(find.byKey(const Key('call-student-h1')), findsOneWidget);

    server.hireSide = 'proof_sent';
    await _show(tester, state, HiresScreen(key: UniqueKey(), jobId: 'shop1', title: 'Shop helper'));
    expect(find.byKey(const Key('hire-photo')), findsOneWidget);
    expect(find.descendant(of: find.byKey(const Key('hire-summary')), matching: find.text('Looks fine')), findsOneWidget);
    await tester.tap(find.byKey(const Key('confirm-h1')));
    await tester.pumpAndSettle();
    expect(server.lastBody, {'decision': 'confirm'});
    expect(find.text('Work confirmed'), findsOneWidget);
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

  testWidgets('a mentor sees the students under them', (tester) async {
    tester.view.physicalSize = const Size(480, 1800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = _FakeServer('mentor');
    final state = await _state(server);
    await state.login('+919800020004');
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('mentor-students')));
    await tester.pumpAndSettle();
    expect(server.requests, contains('GET /mentor/mentees'));
    expect(find.text('2 students · 1 with a photo to sign'), findsOneWidget);
    expect(find.byKey(const Key('mentee-s1')), findsOneWidget);
    expect(find.text('B.A., year 3 · Satara, Maharashtra'), findsOneWidget);
    expect(find.text('1 photo to sign'), findsOneWidget);
    expect(find.text('No card yet'), findsOneWidget, reason: 'Neha has not done Know me');
    expect(find.byKey(const Key('call-s1')), findsOneWidget);
    expect(find.byKey(const Key('call-s2')), findsNothing, reason: 'no number, no call button');
  });
}
