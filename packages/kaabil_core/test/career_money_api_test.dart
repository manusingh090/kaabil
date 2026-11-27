import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:test/test.dart';

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

const _source = {'name': 'IBPS notice', 'url': 'https://ibps.in', 'checked': '2026-11-27', 'basis': 'official'};

void main() {
  test('getCareerCost asks for one route and reads every part', () async {
    late Uri asked;
    final api = KaabilApi(
      baseUrl: 'http://srv',
      token: 'T',
      client: MockClient((req) async {
        asked = req.url;
        return _json({
          'career_id': 'bank_po',
          'title': 'Bank PO',
          'available': true,
          'routes': [
            {
              'route_id': 'degree_po',
              'label': 'Degree, then the IBPS PO exam',
              'months': 12,
              'where': 'home',
              'fees': {'low': 0, 'high': 0, 'sources': []},
              'exams': {
                'low': 175,
                'high': 850,
                'sources': [_source],
              },
              'materials': {'low': 0, 'high': 0, 'sources': []},
              'living': {'low': 0, 'high': 0, 'sources': []},
              'stipend': {'low': 0, 'high': 0, 'sources': []},
              'scholarships': 0,
              'schemes': [],
              'cost_low': 175,
              'cost_high': 850,
              'net_low': 175,
              'net_high': 850,
              'payback_low_pay': {'pay': 48480, 'month': 1},
              'payback_typical_pay': {'pay': 48480, 'month': 1},
              'missing': ['materials'],
            },
          ],
          'salary': {
            'start': {
              'low': 48480,
              'high': 48480,
              'sources': [_source],
            },
            'later': null,
          },
          'eligibility_checked_at': null,
          'assumptions': [],
          'horizon_months': 120,
        });
      }),
    );
    final cost = await api.getCareerCost('bank_po', routeId: 'degree_po', lang: 'hi');
    expect(asked.path, '/careers/bank_po/cost');
    expect(asked.queryParameters, {'route_id': 'degree_po', 'lang': 'hi'});
    expect(cost.available, isTrue);
    final route = cost.routes.single;
    expect(route.exams.high, 850);
    expect(route.exams.sources.single.official, isTrue);
    expect(route.paybackTypicalPay!.month, 1);
    expect(route.missing, ['materials']);
    expect(cost.salary!.start.low, 48480);
    expect(cost.salary!.later, isNull);
    expect(cost.eligibilityCheckedAt, isNull);
  });

  test('the plan carries a cost summary per card', () {
    final plan = CareerPlanData.fromJson({
      'summary': 'Paths that fit.',
      'cards': [],
      'costs': [
        {
          'career_id': 'bank_po',
          'route_id': 'degree_po',
          'net_low': 175,
          'net_high': 850,
          'payback_month': 1,
          'payback_month_low_pay': null,
          'has_salary': true,
        },
      ],
    });
    expect(plan.costs.single.netHigh, 850);
    expect(plan.costs.single.paybackMonthLowPay, isNull);
  });
}
