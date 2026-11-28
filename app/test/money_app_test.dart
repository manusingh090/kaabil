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

Map<String, dynamic> _scheme(String id, String name, String status, {bool teacher = false}) => {
  'scheme_id': id,
  'scheme_name': '$name (official name)',
  'short_name': name,
  'benefit': '₹12,000 a year for the first three years of a degree.',
  'status': status,
  'needs_teacher_check': teacher,
  'criteria': [
    {
      'criterion_id': 'regular_course',
      'text': 'Regular course only, not correspondence or distance learning',
      'ai_verdict': 'met',
      'rule_verdict': status == 'not_eligible' ? 'not_met' : 'met',
      'final': status == 'not_eligible' ? 'not_met' : 'met',
      'clause': {
        'scheme_id': id,
        'clause_id': '4.ii',
        'text': 'Pursuing regular degree courses and not correspondence or distance mode',
        'source_url': 'https://scholarships.gov.in/x.pdf',
      },
      'reason': 'This needs: Regular course only, not correspondence or distance learning.',
    },
  ],
  'missing_documents': [
    {'document_id': 'income_certificate', 'name': 'Income certificate', 'have_it': null},
  ],
  'amounts': [
    {'label': 'Graduation, first three years', 'rupees': 12000, 'period': 'year'},
  ],
  'deadline': {'opens_on': '2026-06-02', 'closes_on': '2026-11-30', 'next_round_note': 'Opens again in June.'},
  'deadline_passed': false,
  'apply_url': 'https://scholarships.gov.in/',
  'rule_version': 1,
};

final _results = [
  _scheme('aicte_pragati_degree', 'AICTE Pragati (degree)', 'not_sure', teacher: true),
  _scheme('pm_usp_csss', 'Central Sector Scholarship', 'not_eligible'),
];

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

/// A server with a saved profile and the Find money chat: consent, question, read-back, results.
class _Server {
  final requests = <String>[];
  final bodies = <String>[];
  bool checked = false;

  Future<http.Response> handle(http.Request req) async {
    requests.add('${req.method} ${req.url.path}');
    switch (req.url.path) {
      case '/auth/verify':
        return _json({'access_token': 'T', 'expires_at': '2026-11-22T10:00:00Z', 'user': _user, 'is_new': false});
      case '/profile/me':
        return _json({
          'student_id': _user['id'],
          'fields': <String, dynamic>{},
          'facts': [],
          'status': 'waiting_teacher',
          'card': {'first_name': 'Rahul', 'strengths': [], 'interests': [], 'goals': [], 'share_code': 'K7Q2M9XA'},
        });
      case '/careers/me':
        return _json({
          'error': {'code': 'career_plan_not_found', 'message': 'no'},
        }, 404);
      case '/eligibility/me':
        if (!checked) {
          return _json({
            'error': {'code': 'eligibility_not_found', 'message': 'no'},
          }, 404);
        }
        return _json({'lang': 'en', 'summary': 'x', 'results': _results, 'updated_at': '2026-11-20T10:00:00Z'});
      case '/chat/turn':
        final body = latin1.decode(req.bodyBytes);
        bodies.add(body);
        final base = {
          'message_id': 'm${requests.length}',
          'thread_id': '665f1c2ab3e4d5f6a7b8c9d1',
          'workflow': 'eligibility',
        };
        final turns = bodies.length;
        if (turns == 1) {
          return _json({...base, 'stage': 'eligibility_consent', 'reply_text': 'May I ask about income?'});
        }
        if (turns == 2) {
          return _json({
            ...base,
            'stage': 'eligibility_questions',
            'reply_text': 'Do you go to college regularly, or study by distance or open learning?',
            'choices': [
              {'id': 'regular', 'label': 'Regular college'},
              {'id': 'distance', 'label': 'Distance or open'},
              {'id': 'skip', 'label': 'Skip'},
            ],
          });
        }
        if (turns == 3) {
          return _json({
            ...base,
            'stage': 'eligibility_questions',
            'reply_text': 'About how much does your whole family earn in a year?',
            'choices': [
              {'id': 'skip', 'label': 'Skip'},
            ],
          });
        }
        if (turns == 4) {
          const back = "Here is what I understood: your family's income is ₹3,00,000 a year. Is this right?";
          return _json({...base, 'stage': 'eligibility_readback', 'reply_text': back, 'readback': back});
        }
        await Future<void>.delayed(const Duration(milliseconds: 100)); // checking takes a while
        checked = true;
        return _json({
          ...base,
          'stage': 'eligibility_results',
          'reply_text': 'You are not eligible for Central Sector Scholarship.',
          'cards': [
            for (final r in _results) {'kind': 'scheme', 'result': r},
          ],
        });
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

void main() {
  setUp(() => useWebFonts = false);

  testWidgets('Find money: consent, question, read-back, results, scheme details', (tester) async {
    tester.view.physicalSize = const Size(500, 2600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = _Server();
    final state = await _state(server);
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('find-money')));
    await tester.pumpAndSettle();
    expect(find.text('Find money'), findsOneWidget);
    expect(find.text('May I ask about income?'), findsOneWidget);
    await tester.tap(find.byKey(const Key('consent-yes')));
    await tester.pumpAndSettle();
    expect(server.bodies[1], contains('agree'));
    expect(find.text('Yes, ask me'), findsOneWidget, reason: 'the consent answer shows in the chat');

    expect(find.byKey(const Key('mic')), findsNothing, reason: 'a question with options is answered by tapping');
    await tester.tap(find.byKey(const Key('choice-distance')));
    await tester.pumpAndSettle();
    expect(server.bodies[2], contains('name="choice"'));
    expect(server.bodies[2], contains('distance'));
    expect(find.text('Distance or open'), findsOneWidget, reason: 'the tapped answer shows in the chat');
    expect(find.byKey(const Key('choice-skip')), findsOneWidget, reason: 'a number question can be skipped');

    await tester.tap(find.byKey(const Key('type')));
    await tester.pump();
    await tester.enterText(find.byKey(const Key('answer')), 'three lakh');
    await tester.tap(find.byKey(const Key('send')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('agree')), findsOneWidget);

    await tester.tap(find.byKey(const Key('agree')));
    await tester.pump(const Duration(milliseconds: 10));
    expect(find.byKey(const Key('checking-schemes')), findsOneWidget);
    expect(find.textContaining('about 30 seconds'), findsOneWidget);
    await tester.pumpAndSettle();
    expect(state.eligibility?.results.length, 2);

    await tester.tap(find.byKey(const Key('see-schemes')));
    await tester.pumpAndSettle();
    expect(find.text('Scholarships and schemes you can claim'), findsOneWidget);
    expect(find.text('Not sure yet'), findsOneWidget);
    expect(find.byKey(const Key('teacher-check-aicte_pragati_degree')), findsOneWidget);
    expect(find.textContaining('nobody should ask you for a fee'), findsOneWidget);
    expect(find.byKey(const Key('fill-form')), findsOneWidget, reason: 'Fill any form lives in Find money');
    expect(
      find.text('Regular course only, not correspondence or distance learning'),
      findsNothing,
      reason: 'the rule checklist waits behind "Why?"',
    );
    await tester.tap(find.byKey(const Key('why-aicte_pragati_degree')));
    await tester.pumpAndSettle();
    expect(find.text('Regular course only, not correspondence or distance learning'), findsOneWidget);

    expect(find.byKey(const Key('scheme-pm_usp_csss')), findsNothing, reason: 'schemes not open are folded');
    await tester.tap(find.byKey(const Key('not-now')));
    await tester.pumpAndSettle();
    expect(find.text('Not eligible'), findsOneWidget);
    await tester.tap(find.byKey(const Key('scheme-pm_usp_csss')));
    await tester.pumpAndSettle();
    expect(find.text('Not met'), findsOneWidget);
    expect(find.byKey(const Key('clause-regular_course')), findsNothing, reason: 'official words are one tap away');
    await tester.tap(find.byKey(const Key('criterion-regular_course')));
    await tester.pumpAndSettle();
    expect(find.textContaining('not correspondence or distance mode'), findsOneWidget, reason: 'the clause is cited');
    expect(find.text('Income certificate'), findsOneWidget);
    expect(find.text('Graduation, first three years: ₹12,000 a year'), findsOneWidget);
    final apply = tester.widget<SelectableText>(find.byKey(const Key('apply-url')));
    expect(apply.data, 'https://scholarships.gov.in/');
    expect(find.byKey(const Key('fill-scheme-form')), findsOneWidget);
  });

  testWidgets('saying no to consent sends "change", and a saved check opens from Home', (tester) async {
    tester.view.physicalSize = const Size(500, 2000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = _Server();
    final state = await _state(server);
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('find-money')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('consent-no')));
    await tester.pumpAndSettle();
    expect(server.bodies[1], contains('change'));
    expect(find.text('No'), findsWidgets);

    server.checked = true;
    await state.refreshEligibility();
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.text('Your scholarships are checked'), findsOneWidget);
    final chats = server.bodies.length;
    await tester.tap(find.byKey(const Key('find-money')));
    await tester.pumpAndSettle();
    expect(find.text('Scholarships and schemes you can claim'), findsOneWidget);
    expect(server.bodies.length, chats, reason: 'a saved check opens without the chat');
  });
}
