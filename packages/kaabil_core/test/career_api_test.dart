import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:test/test.dart';

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

const card = {
  'career_id': 'iti_electrician',
  'title': 'इलेक्ट्रीशियन (आईटीआई)',
  'sector': 'Skilled trades',
  'stem': true,
  'work_type': ['private', 'self-employment'],
  'summary': 'Install and repair wiring.',
  'fit': 'strong',
  'added_by': 'you_named_it',
  'route': {
    'id': 'iti',
    'label': 'ITI Electrician (2 years) after Class 10',
    'where': 'district',
    'duration': '2 years',
    'cost_min': 2000,
    'cost_max': 40000,
    'cost_note': 'government ITI is low-cost',
    'steps': ['Pass Class 10'],
    'status': 'now',
    'status_reasons': [],
  },
  'watch_outs': ['Needs a licence to work alone'],
  'why': [
    {'point': 'You already repair phones.', 'quote': 'I repair phones'},
  ],
  'first_steps': ['Visit the district ITI'],
  'headline': 'Your hands already know this work',
  'earn_after': '2 years',
  'pay_start': '₹10,000–15,000 a month',
  'pay_basis': 'estimate',
};

void main() {
  test('a chat turn carries career cards at the results stage', () {
    final turn = ChatTurn.fromJson({
      'message_id': 'm1',
      'thread_id': 't',
      'workflow': 'career',
      'stage': 'career_results',
      'reply_text': 'Here are paths that fit you.',
      'cards': [
        {'kind': 'career', 'card': card},
      ],
    });
    expect(turn.isDone, isTrue);
    expect(turn.cards, isEmpty);
    final c = turn.careerCards.single;
    expect((c.careerId, c.addedBy, c.route.status, c.route.costMax),
        ('iti_electrician', 'you_named_it', RouteStatus.now, 40000));
    expect(c.why.single.quote, 'I repair phones');
  });

  test('plan, path and feedback', () async {
    final calls = <String>[];
    final api = KaabilApi(
      baseUrl: 'http://srv',
      token: 'T',
      client: MockClient((req) async {
        calls.add('${req.method} ${req.url.path}${req.url.query.isEmpty ? '' : '?${req.url.query}'}');
        switch (req.url.path) {
          case '/careers/me':
            return calls.length == 1
                ? _json({
                    'error': {'code': 'career_plan_not_found', 'message': 'Tap Plan my path first'}
                  }, 404)
                : _json({
                    'lang': 'hi',
                    'summary': 'Paths that fit.',
                    'cards': [card],
                    'ruled_out': [
                      {'career_id': 'army_soldier', 'title': 'Army', 'reason': 'Past the age limit'},
                    ],
                    'excluded': <String>[],
                    'updated_at': '2026-11-19T10:00:00Z',
                  });
          case '/careers/me/feedback':
            expect(jsonDecode(req.body), {'career_id': 'iti_electrician', 'verdict': 'not_fit', 'reason': null});
            return _json({
              'career_id': 'iti_electrician',
              'verdict': 'not_fit',
              'excluded': ['iti_electrician']
            });
        }
        return _json({
          'career_id': 'iti_electrician',
          'title': 'Electrician (ITI)',
          'sector': 'Skilled trades',
          'stem': true,
          'work_type': ['private'],
          'summary': 'Wiring.',
          'routes': [
            {
              'id': 'iti',
              'label': 'ITI',
              'where': 'district',
              'duration': '2 years',
              'cost_min': 2000,
              'cost_max': 40000,
              'steps': ['Pass Class 10'],
              'status': 'blocked',
              'reasons': ['Needs Class 10'],
              'watch_outs': [],
            },
          ],
          'learn': ['House wiring'],
          'ladder': ['Helper', 'Electrician', 'Contractor'],
          'pay': {'start': '₹10,000 a month', 'basis': 'official', 'note': null},
          'earn_after': '2 years',
          'skills_now': ['Fix a plug'],
          'free_learning': [
            {'name': 'Skill India', 'url': 'https://www.skillindiadigital.gov.in'},
          ],
          'sources': [
            {'name': 'NCVT', 'url': 'https://ncvtmis.gov.in', 'checked': 'syllabus page'},
          ],
          'state_link': null,
        });
      }),
    );
    expect(await api.getCareerPlan(), isNull);
    final plan = await api.getCareerPlan();
    expect(plan!.cards.single.title, 'इलेक्ट्रीशियन (आईटीआई)');
    expect(plan.ruledOut.single.reason, 'Past the age limit');
    final path = await api.getCareerPath('iti_electrician', lang: 'hi');
    expect((path.routes.single.status, path.payBasis, path.sources.single.checked),
        (RouteStatus.blocked, 'official', 'syllabus page'));
    expect(await api.careerFeedback('iti_electrician', interested: false), ['iti_electrician']);
    expect(calls, [
      'GET /careers/me',
      'GET /careers/me',
      'GET /careers/iti_electrician?lang=hi',
      'POST /careers/me/feedback',
    ]);
  });
}
