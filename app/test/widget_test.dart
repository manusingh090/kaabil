import 'dart:convert';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_app/app/state.dart';
import 'package:kaabil_app/app/theme.dart';
import 'package:kaabil_app/features/discover/voice_intent.dart';
import 'package:kaabil_app/features/haq/fact_questions.dart';
import 'package:kaabil_app/main.dart';
import 'package:kaabil_app/platform/db/offline_client.dart';
import 'package:kaabil_app/platform/sync/outbox.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:shared_preferences/shared_preferences.dart';

const _student = {
  'id': '11111111-2222-4333-8444-555555555555',
  'role': 'student',
  'name': 'Pooja Patil',
  'lang': 'en',
  'district': 'Pune',
  'capabilities': ['catalog', 'verify_credentials'],
};
const _teacher = {
  'id': '99999999-2222-4333-8444-555555555555',
  'role': 'teacher',
  'name': 'Teacher Patil',
  'lang': 'en',
  'district': 'Pune',
  'capabilities': <String>[],
};

Map<String, dynamic> _scheme(String result, {String? ask}) => {
  'scheme_id': 'nmmss',
  'name': 'National Means-cum-Merit Scholarship',
  'benefit_inr': 12000,
  'result': result,
  'ask_fact': ask,
  'missing_facts': [?ask],
  'reasons': [
    {'text': 'Class is 9 to 12', 'result': 'true'},
  ],
  'documents': ['Income certificate'],
  'deadline': null,
  'apply_url': '',
  'source_url': 'https://scholarships.gov.in',
  'last_checked': null,
};

/// A tiny fake Kaabil server. [log] records "METHOD /path" for every call.
class FakeServer {
  final List<String> log = [];
  final List<Map<String, dynamic>> bodies = [];
  bool down = false;

  http.Response _json(Object body, [int status = 200]) =>
      http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

  Future<http.Response> handle(http.Request req) async {
    if (down) throw http.ClientException('offline', req.url);
    final key = '${req.method} ${req.url.path}';
    log.add(key);
    final body = req.body.isEmpty || !req.headers['content-type']!.contains('json') ? <String, dynamic>{} : jsonDecode(req.body);
    if (body is Map<String, dynamic>) bodies.add(body);
    return switch (key) {
      'GET /health' => _json({'status': 'ok'}),
      'GET /missions' => _json([
        {
          'id': 'm1',
          'posted_by': 'p1',
          'title': 'Water tank log',
          'description': '',
          'steps': ['Photo of the tank'],
          'skill_id': null,
          'pay_inr': 150,
          'district': 'Pune',
          'status': 'open',
          'created_at': DateTime.now().toIso8601String(),
        },
      ]),
      'GET /me/attempts' => _json([]),
      'GET /me/applications' => _json([]),
      'POST /eligibility/check' => _json({
        'results': [
          ((body as Map)['facts'] as Map).containsKey('family_income')
              ? _scheme('eligible')
              : _scheme('maybe', ask: 'family_income'),
        ],
        'facts_used': {},
      }),
      'POST /sync/events' => _json({
        'accepted': [for (final e in (body as Map)['events'] as List) e['id']],
        'duplicates': [],
        'rejected': [],
      }),
      'GET /attempts/pending' => _json([
        {
          'id': 'a1',
          'mission_id': 'm1',
          'user_id': 's1',
          'photo_keys': [],
          'audio_key': null,
          'transcript': 'The tank leaks',
          'ai_check': {},
          'teacher_status': 'pending',
          'review_note': '',
          'created_at': DateTime.now().toIso8601String(),
        },
      ]),
      'GET /teacher/class' => _json([
        {
          'id': 's1',
          'name': 'Pooja Patil',
          'class_id': 'c1',
          'grade': 10,
          'section': 'A',
          'has_profile': true,
          'skills_count': 2,
          'approved_missions': 0,
          'pending_attempts': 1,
        },
      ]),
      'GET /missions/m1' => _json({
        'id': 'm1',
        'posted_by': 'p1',
        'title': 'Water tank log',
        'description': '',
        'steps': [],
        'skill_id': null,
        'pay_inr': 150,
        'district': 'Pune',
        'status': 'open',
        'created_at': null,
      }),
      'POST /attempts/a1/approve' => _json({
        'attempt': {
          'id': 'a1',
          'mission_id': 'm1',
          'user_id': 's1',
          'photo_keys': [],
          'teacher_status': 'approved',
          'ai_check': {},
        },
        'credential': null,
        'wallet_entry': null,
      }),
      'POST /uploads/sign' => _json({
        'key': 'photo/s1/x.jpg',
        'upload_url': 'http://localhost:8000/uploads/local/photo/s1/x.jpg?exp=1&sig=s',
        'method': 'PUT',
        'headers': {'Content-Type': 'image/jpeg'},
        'expires_at': 1,
      }),
      'PUT /uploads/local/photo/s1/x.jpg' => http.Response('', 204),
      'POST /missions/m1/attempts' => _json({
        'id': body['id'],
        'mission_id': 'm1',
        'user_id': 's1',
        'photo_keys': body['photo_keys'],
        'teacher_status': 'pending',
        'ai_check': {},
      }, 201),
      _ => _json({
        'error': {'code': 'not_found', 'message': 'No route $key'},
      }, 404),
    };
  }
}

Future<AppState> _state(FakeServer server, {Map<String, dynamic>? user, bool onboarded = true}) async {
  SharedPreferences.setMockInitialValues({
    'kaabil.server': 'http://localhost:8000',
    if (user != null) 'kaabil.token': 't',
    if (user != null) 'kaabil.user': jsonEncode(user),
    if (user != null && onboarded) 'kaabil.onboarded.${user['id']}': true,
    'kaabil.lang': 'en',
  });
  final prefs = await SharedPreferences.getInstance();
  late AppState state;
  state = AppState(
    prefs,
    client: (s) => OfflineClient(prefs, onNetwork: (_) {}, forceOffline: () => false, inner: MockClient(server.handle)),
  );
  return state;
}

void _phone(WidgetTester tester, {double height = 860}) {
  tester.view.physicalSize = Size(400, height);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
}

void main() {
  useWebFonts = false;

  testWidgets('signed out: the login page asks for a phone number', (tester) async {
    _phone(tester);
    await tester.pumpWidget(KaabilApp(state: await _state(FakeServer())));
    await tester.pumpAndSettle();
    expect(find.text('Send code · कोड भेजें'), findsOneWidget);
    expect(find.text("I'm a teacher · मैं शिक्षक हूँ"), findsOneWidget);
  });

  testWidgets('a new account goes to the welcome steps first', (tester) async {
    _phone(tester);
    await tester.pumpWidget(KaabilApp(state: await _state(FakeServer(), user: _student, onboarded: false)));
    await tester.pumpAndSettle();
    expect(find.text('Welcome!'), findsOneWidget);
    expect(find.text('My parent or guardian agrees'), findsOneWidget); // no date of birth yet = treated as a minor
  });

  testWidgets('student home: the three doors, bottom bar, newest mission and scheme badge', (tester) async {
    _phone(tester, height: 1200);
    await tester.pumpWidget(KaabilApp(state: await _state(FakeServer(), user: _student)));
    await tester.pumpAndSettle();
    expect(find.text('Namaste, Pooja'), findsOneWidget);
    expect(find.text('Know me'), findsOneWidget);
    expect(find.text('Plan my path'), findsOneWidget);
    expect(find.text('Find money'), findsOneWidget);
    expect(find.text('1 new'), findsOneWidget);
    expect(find.textContaining('Water tank log', findRichText: true), findsOneWidget);
    expect(find.text('Missions'), findsOneWidget);
  });

  testWidgets('Haq: answering the one question re-runs the rules and shows "now eligible"', (tester) async {
    _phone(tester);
    final server = FakeServer();
    final state = await _state(server, user: _student);
    await tester.pumpWidget(KaabilApp(state: state));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Money'));
    await tester.pumpAndSettle();

    expect(find.text("What is your family's yearly income?"), findsOneWidget);
    await tester.tap(find.text('₹1–2.5 lakh'));
    await tester.pumpAndSettle();

    expect(find.text('Now eligible · अब मिल सकता है'), findsOneWidget);
    final check = server.bodies.lastWhere((b) => b.containsKey('facts'));
    expect((check['facts'] as Map)['family_income'], 250000);
    // The answer is saved to the profile through the outbox (a sync event).
    expect(server.log, contains('POST /sync/events'));
    expect(state.outbox.jobs, isEmpty);
  });

  testWidgets('teacher mode: approve, undo window, then the decision is sent', (tester) async {
    _phone(tester);
    final server = FakeServer();
    await tester.pumpWidget(KaabilApp(state: await _state(server, user: _teacher)));
    await tester.pumpAndSettle();

    expect(find.text('To approve · जाँच बाकी'), findsOneWidget);
    expect(find.text('Pooja Patil'), findsWidgets);
    await tester.tap(find.text('Approve · सही है'));
    await tester.pump();
    expect(find.text('Undo'), findsOneWidget);
    expect(server.log, isNot(contains('POST /attempts/a1/approve')));

    await tester.pump(const Duration(seconds: 6));
    await tester.pumpAndSettle();
    expect(server.log, contains('POST /attempts/a1/approve'));
    expect(find.text('Undo'), findsNothing);
  });

  test('outbox: a mission attempt waits offline, then uploads and submits once', () async {
    final server = FakeServer()..down = true;
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final api = KaabilApi(baseUrl: 'http://10.0.2.2:8000', token: 't', client: MockClient(server.handle));
    final outbox = Outbox(prefs);
    await outbox.add(
      OutboxJob(
        id: newUuid(),
        kind: 'attempt',
        createdAt: DateTime.now(),
        data: {
          'mission_id': 'm1',
          'title': 'Water tank log',
          'transcript': 'leak',
          'photos': [
            PendingFile(bytes: [1, 2, 3], ext: 'jpg', contentType: 'image/jpeg').toJson(),
          ],
        },
      ),
    );

    expect(await outbox.flush(api), 0);
    expect(Outbox(prefs).waiting, hasLength(1)); // survives an app restart

    server.down = false;
    expect(await outbox.flush(api), 1);
    expect(outbox.jobs, isEmpty);
    // Dev storage URL is rewritten to the address the phone used.
    expect(
      server.log,
      containsAllInOrder(['POST /uploads/sign', 'PUT /uploads/local/photo/s1/x.jpg', 'POST /missions/m1/attempts']),
    );
  });

  test('offline client returns the saved answer when the network is down', () async {
    final server = FakeServer();
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final seen = <bool>[];
    final client = OfflineClient(prefs, onNetwork: seen.add, forceOffline: () => false, inner: MockClient(server.handle));
    final api = KaabilApi(baseUrl: 'http://localhost:8000', token: 't', client: client);

    expect((await api.missions()).single.title, 'Water tank log');
    server.down = true;
    expect((await api.missions()).single.title, 'Water tank log');
    expect(seen, [true, false]);
    await expectLater(api.wallet(), throwsA(isA<ApiException>().having((e) => e.isNetwork, 'network', true)));
  });

  test('voice requests go to the right screen', () {
    expect(routeForRequest('मुझे कौन सी स्कॉलरशिप मिलेगी?'), '/money');
    expect(routeForRequest('what job can I do'), '/path');
    expect(routeForRequest('koi mission hai?'), '/missions');
    expect(routeForRequest('my wallet balance'), '/wallet');
    expect(routeForRequest('hello'), isNull);
  });

  test('typed Haq answers keep their types (rules never coerce)', () {
    expect(parseTyped('₹2,40,000'), 240000);
    expect(parseTyped('haan'), true);
    expect(parseTyped('nahi'), false);
    expect(questionFor('family_income').options.map((o) => o.value), [100000, 250000, 350000, 800000]);
  });
}
