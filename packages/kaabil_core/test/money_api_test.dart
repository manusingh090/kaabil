import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:test/test.dart';

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

const result = {
  'scheme_id': 'pm_usp_csss',
  'scheme_name': 'PM-USP Central Sector Scheme of Scholarship for College and University Students',
  'short_name': 'Central Sector Scholarship',
  'benefit': '₹12,000 a year for the first three years of a degree.',
  'status': 'not_eligible',
  'needs_teacher_check': false,
  'criteria': [
    {
      'criterion_id': 'regular_course',
      'text': 'Regular course only, not correspondence or distance learning',
      'ai_verdict': 'met',
      'rule_verdict': 'not_met',
      'final': 'not_met',
      'clause': {
        'scheme_id': 'pm_usp_csss',
        'clause_id': '4.ii',
        'text': 'Pursuing regular degree courses and not correspondence or distance mode or pursuing Diploma courses;',
        'source_url': 'https://scholarships.gov.in/public/schemeGuidelines/CSSS_GUIDLINES_07022024_updated.pdf',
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

void main() {
  test('a chat turn carries scheme results at the results stage', () {
    final turn = ChatTurn.fromJson({
      'message_id': 'm1',
      'thread_id': 't',
      'workflow': 'eligibility',
      'stage': 'eligibility_results',
      'reply_text': 'You are not eligible for Central Sector Scholarship.',
      'cards': [
        {'kind': 'scheme', 'result': result},
      ],
    });
    expect(turn.isDone, isTrue);
    final r = turn.schemeResults.single;
    expect((r.status, r.shortName, r.amounts.single.rupees),
        (SchemeStatus.notEligible, 'Central Sector Scholarship', 12000));
    final c = r.criteria.single;
    expect((c.aiVerdict, c.ruleVerdict, c.finalVerdict), (Verdict.met, Verdict.notMet, Verdict.notMet));
    expect(c.clause.text, contains('not correspondence or distance mode'));
    expect(r.closesOn, DateTime(2026, 11, 30));
    expect(r.documents.single.name, 'Income certificate');
  });

  test('latest check, or null before the first one', () async {
    var first = true;
    final api = KaabilApi(
      baseUrl: 'http://srv',
      token: 'T',
      client: MockClient((req) async {
        expect(req.url.path, '/eligibility/me');
        if (first) {
          first = false;
          return _json({
            'error': {'code': 'eligibility_not_found', 'message': 'Tap Find money first'},
          }, 404);
        }
        return _json({
          'lang': 'hi',
          'summary': 'x',
          'results': [result],
          'updated_at': '2026-11-20T10:00:00Z'
        });
      }),
    );
    expect(await api.getEligibility(), isNull);
    expect((await api.getEligibility())!.results.single.schemeId, 'pm_usp_csss');
  });

  test('a question carries choices, and a tapped choice is sent back', () async {
    final turn = ChatTurn.fromJson({
      'message_id': 'm1',
      'thread_id': 't',
      'workflow': 'eligibility',
      'stage': 'eligibility_questions',
      'reply_text': 'क्या आप नियमित कॉलेज जाते हैं?',
      'choices': [
        {'id': 'regular', 'label': 'नियमित कॉलेज'},
        {'id': 'skip', 'label': 'छोड़ें'},
      ],
    });
    expect([for (final c in turn.choices) (c.id, c.label)], [('regular', 'नियमित कॉलेज'), ('skip', 'छोड़ें')]);

    String? body;
    final api = KaabilApi(
      baseUrl: 'http://srv',
      token: 'T',
      client: MockClient((req) async {
        body = latin1.decode(req.bodyBytes);
        return _json({
          'message_id': 'm2',
          'thread_id': 't',
          'workflow': 'eligibility',
          'stage': 'eligibility_questions',
          'reply_text': 'Is your college a government college?',
        });
      }),
    );
    final next = await api.chatTurn(messageId: 'm2', lang: 'en', threadId: 't', choice: 'regular');
    expect(next.choices, isEmpty);
    expect(body, contains('name="choice"'));
    expect(body, contains('regular'));
  });
}
