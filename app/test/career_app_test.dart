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

const _user = {
  'id': '665f1c2ab3e4d5f6a7b8c9d0',
  'role': 'student',
  'name': 'Rahul',
  'lang': 'en',
  'phone_last4': '0001',
  'is_minor': true,
};

Map<String, dynamic> _card(String id, String title, {bool stem = true}) => {
  'career_id': id,
  'title': title,
  'sector': 'Skilled trades',
  'stem': stem,
  'work_type': ['private'],
  'summary': 'Install and repair wiring.',
  'fit': 'strong',
  'added_by': id == 'nurse' ? 'you_named_it' : 'agent',
  'route': {
    'id': 'iti',
    'label': 'ITI after Class 10',
    'where': 'district',
    'duration': '2 years',
    'cost_min': 2000,
    'cost_max': 140000,
    'steps': ['Pass Class 10'],
    'status': 'now',
    'status_reasons': [],
  },
  'watch_outs': ['Needs a licence'],
  'why': [
    {'point': 'You already repair phones.', 'quote': 'I repair phones'},
  ],
  'first_steps': ['Visit the district ITI'],
  'headline': 'Your hands already know this work',
  'earn_after': '2 years',
  'pay_start': '₹10,000 a month',
  'pay_basis': 'estimate',
};

final _cards = [_card('iti_electrician', 'Electrician (ITI)'), _card('nurse', 'Nurse', stem: false)];

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

/// A server with a saved profile and the Plan my path chat: question, read-back, results.
class _Server {
  final requests = <String>[];
  bool hasProfile = true;
  bool planned = false;
  final excluded = <String>[];

  Future<http.Response> handle(http.Request req) async {
    requests.add('${req.method} ${req.url.path}');
    switch (req.url.path) {
      case '/auth/verify':
        return _json({'access_token': 'T', 'expires_at': '2026-11-22T10:00:00Z', 'user': _user, 'is_new': false});
      case '/profile/me':
        if (!hasProfile) {
          return _json({
            'error': {'code': 'profile_not_found', 'message': 'no'},
          }, 404);
        }
        return _json({
          'student_id': _user['id'],
          'fields': <String, dynamic>{},
          'facts': [],
          'status': 'waiting_teacher',
          'card': {'first_name': 'Rahul', 'strengths': [], 'interests': [], 'goals': [], 'share_code': 'K7Q2M9XA'},
        });
      case '/careers/me':
        if (!planned) {
          return _json({
            'error': {'code': 'career_plan_not_found', 'message': 'no'},
          }, 404);
        }
        return _json({
          'lang': 'en',
          'summary': 'Paths that fit.',
          'cards': [
            for (final c in _cards)
              if (!excluded.contains(c['career_id'])) c,
          ],
          'ruled_out': [
            {'career_id': 'army_soldier', 'title': 'Army soldier', 'reason': 'Past the age limit'},
          ],
          'excluded': excluded,
          'updated_at': '2026-11-19T10:00:00Z',
        });
      case '/careers/me/feedback':
        final body = jsonDecode(req.body) as Map;
        if (body['verdict'] == 'not_fit') excluded.add(body['career_id'] as String);
        return _json({'career_id': body['career_id'], 'verdict': body['verdict'], 'excluded': excluded});
      case '/careers/iti_electrician':
        return _json({
          'career_id': 'iti_electrician',
          'title': 'Electrician (ITI)',
          'sector': 'Skilled trades',
          'stem': true,
          'work_type': ['private'],
          'summary': 'Wiring and motors.',
          'routes': [
            {
              'id': 'diploma',
              'label': 'Diploma in Electrical Engineering',
              'where': 'city',
              'duration': '3 years',
              'cost_min': 30000,
              'cost_max': 150000,
              'steps': ['Pass Class 10 with Maths'],
              'status': 'blocked',
              'reasons': ['Needs Maths in Class 10'],
              'watch_outs': [],
            },
          ],
          'learn': ['House wiring'],
          'ladder': ['Helper', 'Electrician', 'Contractor'],
          'pay': {'start': '₹12,000 a month', 'basis': 'official', 'note': null},
          'earn_after': '2 years',
          'skills_now': [],
          'free_learning': [],
          'sources': [
            {'name': 'NCVT', 'url': 'https://ncvtmis.gov.in', 'checked': 'trade page'},
          ],
          'state_link': null,
        });
      case '/chat/turn':
        final body = latin1.decode(req.bodyBytes);
        final base = {
          'message_id': 'm${requests.length}',
          'thread_id': '665f1c2ab3e4d5f6a7b8c9d1',
          'workflow': 'career',
        };
        if (body.contains('agree')) {
          await Future<void>.delayed(const Duration(milliseconds: 100)); // making a plan takes a while
          planned = true;
          return _json({
            ...base,
            'stage': 'career_results',
            'reply_text': 'Here are paths that fit you.',
            'cards': [
              for (final c in _cards) {'kind': 'career', 'card': c},
            ],
          });
        }
        if (body.contains('start')) {
          return _json({
            ...base,
            'stage': 'career_questions',
            'reply_text': 'How old are you, and how far can you go to study?',
          });
        }
        const back = 'You are 17 and can study in your district. Is this right?';
        return _json({...base, 'stage': 'career_readback', 'reply_text': back, 'readback': back});
    }
    return _json({
      'error': {'code': 'not_found', 'message': 'no'},
    }, 404);
  }
}

Future<ProfileState> _state(_Server server) async {
  SharedPreferences.setMockInitialValues({});
  final state = ProfileState(
    await SharedPreferences.getInstance(),
    api: KaabilApi(baseUrl: 'http://srv', client: MockClient(server.handle)),
  );
  await state.setLang('en');
  await state.restore();
  await state.login('+919800000001');
  return state;
}

Future<void> _tall(WidgetTester tester) async {
  tester.view.physicalSize = const Size(500, 2400);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
}

void main() {
  setUp(() => useWebFonts = false);

  testWidgets('Plan my path: question, read-back, paths, not for me, path details', (tester) async {
    await _tall(tester);
    final server = _Server();
    final state = await _state(server);
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('plan-path')));
    await tester.pumpAndSettle();
    expect(find.text('How old are you, and how far can you go to study?'), findsOneWidget);
    expect(find.text('Plan my path'), findsOneWidget);
    expect(find.byKey(const Key('progress-text')), findsNothing, reason: 'no "Question n / 5" here');

    await tester.tap(find.byKey(const Key('type')));
    await tester.pump();
    await tester.enterText(find.byKey(const Key('answer')), 'I am 17 and can study in my district.');
    await tester.tap(find.byKey(const Key('send')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('agree')), findsOneWidget, reason: 'the read-back asks Yes / Change');

    await tester.tap(find.byKey(const Key('agree')));
    await tester.pump(const Duration(milliseconds: 10));
    expect(find.byKey(const Key('making-plan')), findsOneWidget, reason: 'the plan wait says what is happening');
    expect(find.textContaining('about 20 seconds'), findsOneWidget);
    await tester.pumpAndSettle();
    expect(state.careerPlan?.cards.length, 2);
    await tester.tap(find.byKey(const Key('see-paths')));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('pick-iti_electrician')), findsOneWidget);
    expect(find.byKey(const Key('pick-nurse')), findsOneWidget);
    expect(find.byKey(const Key('career-iti_electrician')), findsOneWidget, reason: 'the first path is shown');
    expect(find.byKey(const Key('career-nurse')), findsNothing, reason: 'one path at a time');
    expect(find.text('₹2,000 – ₹1,40,000'), findsOneWidget);
    expect(find.text('You can start now'), findsOneWidget);
    expect(find.text('Visit the district ITI'), findsOneWidget, reason: 'first steps as a timeline');
    expect(find.text('You already repair phones.'), findsNothing, reason: '"Why it fits you" is folded');
    await tester.tap(find.byKey(const Key('why-iti_electrician')));
    await tester.pumpAndSettle();
    expect(find.text('You already repair phones.'), findsOneWidget);

    await tester.tap(find.byKey(const Key('pick-nurse')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('career-nurse')), findsOneWidget);
    expect(find.text('You named this'), findsOneWidget);
    await tester.tap(find.byKey(const Key('not-fit-nurse')));
    await tester.pumpAndSettle();
    expect(server.requests, contains('POST /careers/me/feedback'));
    expect(find.byKey(const Key('pick-nurse')), findsNothing);
    expect(find.byKey(const Key('career-iti_electrician')), findsOneWidget, reason: 'the next path is shown');
    expect(server.excluded, ['nurse']);

    await tester.tap(find.byKey(const Key('open-iti_electrician')));
    await tester.pumpAndSettle();
    expect(find.text('Diploma in Electrical Engineering'), findsOneWidget);
    expect(find.text('Not open to you now'), findsOneWidget);
    expect(find.text('Needs Maths in Class 10'), findsOneWidget);
    expect(find.text('Helper  ›  Electrician  ›  Contractor'), findsOneWidget);
  });

  testWidgets('Plan my path asks for Know me first, and opens a saved plan', (tester) async {
    await _tall(tester);
    final server = _Server()..hasProfile = false;
    final state = await _state(server);
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('plan-path')));
    await tester.pump();
    expect(find.byKey(const Key('know-me-first')), findsOneWidget);
    expect(server.requests, isNot(contains('POST /chat/turn')));

    server
      ..hasProfile = true
      ..planned = true;
    await state.refreshProfile();
    await state.refreshCareerPlan();
    await tester.pumpAndSettle();
    expect(find.text('Your paths are ready'), findsOneWidget);
    await tester.tap(find.byKey(const Key('plan-path')));
    await tester.pumpAndSettle();
    expect(find.text('Based on your Kaabil Card'), findsOneWidget);
    expect(find.byKey(const Key('career-iti_electrician')), findsOneWidget);
    expect(server.requests, isNot(contains('POST /chat/turn')), reason: 'a saved plan opens without the chat');
  });
}
