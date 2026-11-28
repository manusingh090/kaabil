import 'dart:convert';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_app/app/theme.dart';
import 'package:kaabil_app/profile/app.dart';
import 'package:kaabil_app/profile/location.dart';
import 'package:kaabil_app/profile/screens/mentor_screens.dart';
import 'package:kaabil_app/profile/screens/mission_screens.dart';
import 'package:kaabil_app/profile/screens/near_me_screens.dart';
import 'package:kaabil_app/profile/state.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:shared_preferences/shared_preferences.dart';

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

const _student = '665f1c2ab3e4d5f6a7b8c9d0';
const _mentor = '665f1c2ab3e4d5f6a7b8c9d1';
const _cohort = '665f1c2ab3e4d5f6a7b8c9d2';
const _group = '665f1c2ab3e4d5f6a7b8c9d3';

Map<String, dynamic> _user(String role) => {
  'id': role == 'mentor' ? _mentor : _student,
  'role': role,
  'name': role == 'mentor' ? 'Ravi Patil' : 'Rahul',
  'lang': 'en',
  'phone_last4': '0001',
  'is_minor': true,
};

Map<String, dynamic> _item(String id, String kind, double lat, double lon, {bool fits = false, double km = 2}) => {
  'id': id,
  'kind': kind,
  'sub_kind': kind == 'institute' ? 'iti' : kind,
  'lat': lat,
  'lon': lon,
  'title': id == 'govt_iti_satara' ? 'Government ITI Satara' : id,
  'subtitle': 'ITI · Electrician',
  'distance_km': km,
  'fits': fits,
  'approximate': kind != 'institute',
};

Map<String, dynamic> _map(String source) => {
  'centre': {
    'lat': source == 'location' ? 17.70 : 17.68,
    'lon': 74.02,
    'source': source,
    'district': 'Satara',
    'label': source == 'location' ? 'Near you' : 'Satara district',
  },
  'radius_km': 40,
  'items': [
    _item('govt_iti_satara', 'institute', 17.69, 74.006, fits: true, km: 1.2),
    _item('gce_karad', 'institute', 17.28, 74.17, km: 45),
    _item(_mentor, 'mentor', 17.68, 74.02, fits: true),
    _item('gvt_electrician_apprentice', 'opening', 17.68, 74.02, fits: true),
    {
      ..._item('limb_water_tank', 'mission', 17.733, 73.962, fits: true, km: 7.9),
      'sub_kind': 'water_tank_check',
      'title': 'Check the village water tank',
      'subtitle': 'Limb · ₹70 · Field survey',
      'radius_m': 20,
    },
  ],
  'counts': {
    'institutes': 2,
    'institutes_fit': 1,
    'mentors': 1,
    'jobs': 0,
    'internships': 1,
    'tasks': 0,
    'missions': 1,
  },
  'careers': ['Electrician (ITI)'],
};

Map<String, dynamic> _cohortJson({String? myStatus, bool announceOnly = false}) => {
  'id': _cohort,
  'name': 'Satara wiring and repair crew',
  'about': 'Students heading to ITI electrician work.',
  'mentor': {
    'id': _mentor,
    'name': 'Ravi Patil',
    'phone': '+919800020001',
    'title': 'Electrician, 12 years',
    'organisation': {'id': 'gram_vikas_trust', 'name': 'Gram Vikas Trust', 'kind': 'ngo', 'verified': true},
  },
  'career_ids': ['iti_electrician'],
  'career_titles': ['Electrician (ITI)'],
  'district': 'Satara',
  'languages': ['mr', 'hi'],
  'open': true,
  'announce_only': announceOnly,
  'pinned': null,
  'capacity': 30,
  'members_count': myStatus == 'member' ? 2 : 1,
  'my_status': myStatus,
  'conversation_id': _group,
  'score': 4.2,
  'why': ['Same paths as your plan: Electrician (ITI)', 'In your district (Satara)'],
  'members': [
    {
      'person': {
        'id': '665f1c2ab3e4d5f6a7b8c9d9',
        'name': 'Pooja Shinde',
        'role': 'student',
        'phone': '+919800030001',
        'lang': 'mr',
        'studies': 'Class 12',
        'place': 'Satara, Maharashtra',
        'careers': [],
      },
      'status': 'member',
      'since': '2026-11-28T10:00:00Z',
    },
  ],
};

class _FakeServer {
  _FakeServer(this.role);

  final String role;
  final requests = <String>[];
  final queries = <String, Map<String, String>>{};
  String? myStatus;
  final sent = <Map<String, String>>[];

  Future<http.Response> handle(http.Request req) async {
    requests.add('${req.method} ${req.url.path}');
    queries[req.url.path] = req.url.queryParameters;
    switch ((req.method, req.url.path)) {
      case ('POST', '/auth/verify'):
        return _json({'access_token': 'T', 'expires_at': '2026-11-29T10:00:00Z', 'user': _user(role), 'is_new': false});
      case ('GET', '/me'):
        return _json(_user(role));
      case ('GET', '/map'):
        return _json(_map(req.url.queryParameters.containsKey('lat') ? 'location' : 'district'));
      case ('GET', '/missions'):
        return _json({
          'has_mentor': true,
          'earnings': {'approved': 0, 'owed': 0, 'held_for_guardian': 0},
          'missions': [
            for (final id in ['tree_guard', 'water_tank_check'])
              {
                'id': id,
                'title': id == 'tree_guard' ? 'Plant a tree' : 'Check the village water tank',
                'why': 'Helps the panchayat plan repairs.',
                'steps': ['Go with an adult', 'Take one clear photo'],
                'skill': 'Field survey',
                'pay': {'student': 70, 'mentor': 10, 'kaabil': 20},
                'funded_by': 'CSR partner (demo)',
                'minutes': 45,
              },
          ],
        });
      case ('GET', '/conversations'):
        return _json([
          if (myStatus == 'member')
            {
              'id': _group,
              'kind': 'group',
              'title': 'Satara wiring and repair crew',
              'cohort_id': _cohort,
              'other': null,
              'members_count': 3,
              'can_post': true,
              'pinned': null,
              'last_message_at': null,
              'last_text': null,
              'unread': 0,
            },
        ]);
      case ('GET', '/cohorts'):
        return _json([_cohortJson(myStatus: myStatus)]);
      case ('GET', '/cohorts/$_cohort'):
        return _json(_cohortJson(myStatus: myStatus));
      case ('POST', '/cohorts/$_cohort/join'):
        myStatus = 'member';
        return _json(_cohortJson(myStatus: myStatus));
      case ('GET', '/conversations/$_group/messages'):
        return _json({
          'conversation': {
            'id': _group,
            'kind': 'group',
            'title': 'Satara wiring and repair crew',
            'cohort_id': _cohort,
            'other': null,
            'members_count': 3,
            'can_post': true,
            'pinned': 'ITI admissions close on Friday',
            'last_message_at': null,
            'last_text': null,
            'unread': 0,
          },
          'messages': [
            if (req.url.queryParameters['after'] == null)
              {
                'id': '665f1c2ab3e4d5f6a7b8c9e1',
                'sender': {'id': _mentor, 'name': 'Ravi Patil', 'role': 'mentor'},
                'mine': false,
                'text': 'Come to the ITI tomorrow',
                'original': 'उद्या ITI ला या',
                'lang': 'mr',
                'translated': true,
                'has_voice': true,
                'created_at': '2026-11-28T10:00:00Z',
              },
          ],
          'server_time': '2026-11-28T10:00:01Z',
        });
      case ('POST', '/conversations/$_group/messages'):
        sent.add({'body': req.body});
        return _json({
          'id': '665f1c2ab3e4d5f6a7b8c9e2',
          'sender': {'id': _student, 'name': 'Rahul', 'role': 'student'},
          'mine': true,
          'text': 'I will come',
          'original': 'I will come',
          'lang': 'en',
          'translated': true,
          'has_voice': false,
          'created_at': '2026-11-28T10:01:00Z',
        });
      case ('GET', '/cohorts/mine'):
        return _json([_cohortJson(myStatus: null)]);
    }
    return _json({
      'error': {'code': 'not_found', 'message': 'no'},
    }, 404);
  }
}

class _FakeLocator implements Locator {
  _FakeLocator(this.spot);

  final Spot? spot;
  int calls = 0;

  @override
  Future<Spot?> locate() async {
    calls++;
    return spot;
  }

  @override
  Future<Fix?> fix() async => null;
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

Future<void> _open(WidgetTester tester, Widget screen) async {
  final context = tester.element(find.byType(Scaffold).first);
  Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => screen));
  await tester.pumpAndSettle();
}

void main() {
  setUp(() => useWebFonts = false);

  testWidgets('Near me opens on the district at once, then moves to the device and filters on the phone', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(480, 1400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = _FakeServer('student');
    final state = await _state(server);
    await state.login('+919800000001');
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('near-me')), findsOneWidget);
    expect(server.requests, contains('GET /map'), reason: 'Home fetches the map in the background');

    final locator = _FakeLocator((lat: 17.70, lon: 74.02));
    await _open(tester, NearMeScreen(locator: locator, showTiles: false));
    expect(find.text('Satara district · within 40 km'), findsOneWidget);
    expect(find.byKey(const Key('pin-govt_iti_satara')), findsOneWidget);
    expect(find.byKey(const Key('row-govt_iti_satara')), findsOneWidget);
    expect(locator.calls, 0, reason: 'location is asked only after the student says yes');

    await tester.tap(find.byKey(const Key('use-location')));
    await tester.pumpAndSettle();
    expect(locator.calls, 1);
    expect(server.queries['/map'], containsPair('lat', '17.70000'));
    expect(find.byKey(const Key('you-are-here')), findsOneWidget);
    expect(state.locationAllowed, isTrue);

    await tester.tap(find.byKey(const Key('filter-institutes')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('row-govt_iti_satara')), findsNothing, reason: 'filters work without the server');
    await tester.tap(find.byKey(const Key('filter-institutes')));
    await tester.tap(find.byKey(const Key('fits-only')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('row-gce_karad')), findsNothing);
    expect(find.byKey(const Key('row-govt_iti_satara')), findsOneWidget);

    await tester.tap(find.byKey(const Key('fits-only')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('filter-missions')), findsOneWidget);
    expect(find.textContaining('Gaon Missions  1'), findsOneWidget);
    await tester.ensureVisible(find.byKey(const Key('row-limb_water_tank')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('row-limb_water_tank')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('proof-radius')), findsOneWidget);
    expect(find.textContaining('within 20 m'), findsOneWidget);
    expect(find.byKey(const Key('proof-area')), findsOneWidget, reason: 'the proof ring is drawn');
    await tester.tap(find.byKey(const Key('details')));
    await tester.pumpAndSettle();
    expect(find.byType(MissionScreen), findsOneWidget, reason: 'Details opens this one mission, not the list');
    expect(find.byType(MissionsScreen), findsNothing);
    expect(find.text('Check the village water tank'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('filter-missions')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('row-limb_water_tank')), findsNothing, reason: 'the Gaon Missions filter hides them');

    await tester.tap(find.byKey(const Key('row-govt_iti_satara')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('pin-card')), findsOneWidget);
    expect(find.byKey(const Key('directions')), findsOneWidget);
    expect(find.byKey(const Key('details')), findsOneWidget);
    expect(
      find.descendant(of: find.byType(FlutterMap), matching: find.byKey(const Key('pin-card'))),
      findsNothing,
      reason: 'the card sits below the map, never on top of it',
    );
    expect(find.byKey(const Key('zoom-in')), findsOneWidget, reason: 'the map controls stay usable');
    await tester.tap(find.byKey(const Key('close-pin')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('pin-card')), findsNothing);

    await tester.ensureVisible(find.byKey(const Key('row-$_mentor')));
    await tester.tap(find.byKey(const Key('row-$_mentor')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('directions')), findsNothing, reason: 'a mentor pin is an area, not an address');
    expect(find.text('See mentor'), findsOneWidget);
  });

  testWidgets('location refused keeps the district map', (tester) async {
    tester.view.physicalSize = const Size(480, 1400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = _FakeServer('student');
    final state = await _state(server);
    await state.login('+919800000001');
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();
    await _open(tester, NearMeScreen(locator: _FakeLocator(null), showTiles: false));
    await tester.tap(find.byKey(const Key('use-location')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('no-location')), findsOneWidget);
    expect(find.text('Satara district · within 40 km'), findsOneWidget);
    expect(find.byKey(const Key('you-are-here')), findsNothing);
  });

  testWidgets('a student sees why a cohort fits, joins, calls and chats in the group', (tester) async {
    tester.view.physicalSize = const Size(480, 1600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = _FakeServer('student');
    final state = await _state(server);
    await state.login('+919800000001');
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('mentors')));
    await tester.pumpAndSettle();
    expect(find.text('In your district (Satara)'), findsOneWidget);
    await tester.tap(find.byKey(const Key('cohort-$_cohort')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('call-+919800020001')), findsOneWidget, reason: 'demo: the mentor number shows');
    expect(find.textContaining('+919800030001'), findsOneWidget, reason: 'members and their numbers show');

    await tester.tap(find.byKey(const Key('join-cohort')));
    await tester.pumpAndSettle();
    expect(server.requests, contains('POST /cohorts/$_cohort/join'));
    await tester.tap(find.byKey(const Key('open-group-chat')));
    await tester.pumpAndSettle();
    expect(find.text('Come to the ITI tomorrow'), findsOneWidget);
    expect(find.byKey(const Key('chat-pinned')), findsOneWidget);
    await tester.tap(find.text('Show original'));
    await tester.pumpAndSettle();
    expect(find.text('उद्या ITI ला या'), findsOneWidget);

    await tester.enterText(find.byKey(const Key('chat-input')), 'I will come');
    await tester.tap(find.byKey(const Key('chat-send')));
    await tester.pumpAndSettle();
    expect(server.sent.single['body'], contains('I will come'));
    expect(find.text('I will come'), findsOneWidget);
  });

  testWidgets('a mentor logs in to their own home with their cohorts', (tester) async {
    tester.view.physicalSize = const Size(480, 1400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = _FakeServer('mentor');
    final state = await _state(server);
    await state.login('+919800020001');
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();
    expect(find.byType(MentorHomeScreen), findsOneWidget);
    expect(find.text('Satara wiring and repair crew'), findsOneWidget);
  });
}
