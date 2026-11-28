import 'dart:convert';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_app/app/theme.dart';
import 'package:kaabil_app/profile/app.dart';
import 'package:kaabil_app/profile/screens/cost_screens.dart';
import 'package:kaabil_app/profile/state.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:shared_preferences/shared_preferences.dart';

Map<String, dynamic> _src(String name, String basis) => {
  'name': name,
  'url': 'https://example.gov.in/$name',
  'checked': '2026-11-27',
  'basis': basis,
  'note': 'Note for $name',
};

Map<String, dynamic> _part(
  int low,
  int high, [
  List<Map<String, dynamic>> sources = const [],
]) => {'low': low, 'high': high, 'sources': sources, 'note': null};

/// A cost answer as the server sends it: a technical degree with a counted scheme and one to check.
final costJson = <String, dynamic>{
  'career_id': 'software_developer',
  'title': 'Software developer',
  'available': true,
  'message': null,
  'routes': [
    {
      'route_id': 'btech',
      'label': 'B.Tech',
      'months': 48,
      'where': 'home',
      'fees': _part(400000, 480000, [_src('AICTE fee', 'official')]),
      'exams': _part(0, 0),
      'materials': _part(0, 0),
      'living': _part(0, 0),
      'stipend': _part(0, 0),
      'scholarships': 150000,
      'schemes': [
        {
          'scheme_id': 'aicte_pragati_degree',
          'name': 'AICTE Pragati',
          'status': 'counted',
          'per_year': 50000,
          'years': 3,
          'rupees': 150000,
          'reason': 'You look eligible',
          'sources': [_src('Pragati clause 4.1', 'official')],
        },
        {
          'scheme_id': 'pm_usp_csss',
          'name': 'PM-USP Central Sector Scholarship',
          'status': 'need_checking',
          'per_year': 12000,
          'years': 3,
          'rupees': 0,
          'reason': 'Some rules still need checking',
          'sources': [],
        },
      ],
      'cost_low': 400000,
      'cost_high': 480000,
      'net_low': 250000,
      'net_high': 330000,
      'payback_low_pay': {'pay': 20000, 'month': 17},
      'payback_typical_pay': {'pay': 30000, 'month': 11},
      'missing': ['exams', 'materials'],
      'note': null,
    },
  ],
  'salary': {
    'start': {
      'low': 20000,
      'high': 40000,
      'sources': [_src('Pay survey', 'estimate')],
    },
    'later': {
      'low': 35000,
      'high': 70000,
      'sources': [_src('Pay survey', 'estimate')],
    },
    'note': null,
  },
  'eligibility_checked_at': '2026-11-20T10:00:00Z',
  'assumptions': [],
  'horizon_months': 120,
};

const _user = {
  'id': '665f1c2ab3e4d5f6a7b8c9d0',
  'role': 'student',
  'name': 'Rahul',
  'lang': 'en',
  'phone_last4': '0001',
  'is_minor': true,
};

http.Response _json(Object body, [int status = 200]) => http.Response.bytes(
  utf8.encode(jsonEncode(body)),
  status,
  headers: {'content-type': 'application/json'},
);

Future<ProfileState> _state(Map<String, dynamic> cost) async {
  SharedPreferences.setMockInitialValues({});
  final state = ProfileState(
    await SharedPreferences.getInstance(),
    api: KaabilApi(
      baseUrl: 'http://srv',
      client: MockClient((req) async {
        if (req.url.path == '/auth/verify') {
          return _json({
            'access_token': 'T',
            'expires_at': '2026-11-22T10:00:00Z',
            'user': _user,
            'is_new': false,
          });
        }
        if (req.url.path == '/careers/${cost['career_id']}/cost') {
          return _json(cost);
        }
        return _json({
          'error': {'code': 'not_found', 'message': 'no'},
        }, 404);
      }),
    ),
  );
  await state.setLang('en');
  await state.login('+919800000001');
  return state;
}

Future<void> _show(WidgetTester tester, Map<String, dynamic> cost) async {
  tester.view.physicalSize = const Size(500, 2600);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final state = await _state(cost);
  await tester.pumpWidget(
    ProfileScope(
      state: state,
      child: MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(
            // A new key per call, so a second answer is loaded rather than the first one kept.
            child: CostSection(key: UniqueKey(), careerId: cost['career_id'] as String),
          ),
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  setUp(() => useWebFonts = false);

  test('Indian rupee ranges', () {
    expect(inrRange(300000, 300000), '₹3,00,000');
    expect(inrRange(2000, 150000), '₹2,000 – ₹1,50,000');
  });

  testWidgets('Cost and pay: charts, figures, payback, sources on a tap', (
    tester,
  ) async {
    await _show(tester, costJson);

    expect(find.byKey(const Key('cost-section')), findsOneWidget);
    expect(find.byKey(const Key('cost-bars')), findsOneWidget);
    expect(find.byKey(const Key('salary-bars')), findsOneWidget);
    expect(find.byKey(const Key('payback-line')), findsOneWidget);

    expect(
      find.text('₹4,00,000 – ₹4,80,000'),
      findsOneWidget,
      reason: 'course fees in Indian format',
    );
    expect(
      find.text('− ₹1,50,000'),
      findsOneWidget,
      reason: 'the counted scholarship',
    );
    expect(
      find.text('₹2,50,000 – ₹3,30,000'),
      findsOneWidget,
      reason: 'net cost',
    );
    expect(
      find.byKey(const Key('check-pm_usp_csss')),
      findsOneWidget,
      reason: 'not sure: shown apart',
    );
    expect(
      find.text('₹20,000 – ₹40,000'),
      findsOneWidget,
      reason: 'starting pay a month',
    );
    expect(find.textContaining('Pays back in 11 months'), findsOneWidget);
    expect(find.textContaining('17 months at the lowest pay'), findsOneWidget);
    expect(
      find.text('no figure yet'),
      findsNWidgets(2),
      reason: 'exams and materials are missing',
    );
    expect(find.text('official'), findsWidgets);
    expect(find.text('estimate'), findsWidgets);

    await tester.tap(find.byKey(const Key('cost-row-fees')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('sources-sheet')), findsOneWidget);
    expect(find.text('https://example.gov.in/AICTE fee'), findsOneWidget);
    expect(
      find.textContaining('Official · checked 2026-11-27'),
      findsOneWidget,
    );
  });

  testWidgets('A path with no cost data says so', (tester) async {
    await _show(tester, {
      'career_id': 'nurse',
      'title': 'Nurse',
      'available': false,
      'message': 'No checked cost data for this path yet.',
      'routes': [],
    });
    expect(find.byKey(const Key('cost-none')), findsOneWidget);
    expect(find.byKey(const Key('cost-bars')), findsNothing);
  });

  testWidgets(
    'Nothing to pay back when stipend covers the cost; no salary data',
    (tester) async {
      final route =
          Map<String, dynamic>.from((costJson['routes'] as List).first as Map)
            ..['net_low'] = 0
            ..['net_high'] = 0
            ..['payback_low_pay'] = {'pay': 20000, 'month': 0}
            ..['payback_typical_pay'] = {'pay': 30000, 'month': 0};
      await _show(tester, {
        ...costJson,
        'routes': [route],
      });
      expect(find.textContaining('Nothing to pay back'), findsOneWidget);
      expect(find.byKey(const Key('payback-line')), findsNothing);

      await _show(tester, {...costJson, 'salary': null});
      expect(find.byKey(const Key('salary-none')), findsOneWidget);
      expect(find.byKey(const Key('payback-text')), findsNothing);
    },
  );
}
