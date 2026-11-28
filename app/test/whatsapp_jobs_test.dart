import 'dart:convert';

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

void main() {
  testWidgets('employer login opens private review and publishes the corrected wage', (tester) async {
    tester.view.physicalSize = const Size(520, 1600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    useWebFonts = false;
    SharedPreferences.setMockInitialValues({});
    final fields = <String, dynamic>{
      'shop': 'Gupta Kirana',
      'role': 'Shop helper',
      'village': 'Rampur',
      'days': 'Mon-Sat',
      'hours': '4-8 pm',
      'openings': 1,
      'pay': 5000,
      'period': 'month',
    };
    Map<String, dynamic>? confirmed;
    final client = MockClient((request) async {
      Object response;
      switch ((request.method, request.url.path)) {
        case ('POST', '/auth/verify'):
          response = {
            'access_token': 'demo',
            'user': {'id': 'owner', 'role': 'partner', 'partner_type': 'employer'},
          };
        case ('PATCH', '/me'):
          expect(jsonDecode(request.body), {'lang': 'en'});
          response = {'id': 'owner', 'role': 'partner', 'partner_type': 'employer', 'lang': 'en'};
        case ('GET', '/employer/jobs'):
          response = [
            {
              'id': 'vacancy',
              'status': confirmed == null ? 'draft' : 'published',
              'details': confirmed ?? fields,
              'transcript': 'Five thousand per month',
            },
          ];
        case ('POST', '/employer/jobs/vacancy/publish'):
          confirmed = jsonDecode(request.body) as Map<String, dynamic>;
          response = {'id': 'vacancy', 'status': 'published', 'details': confirmed};
        default:
          fail('Unexpected request ${request.url.path}');
      }
      return http.Response(jsonEncode(response), 200);
    });
    final state = ProfileState(
      await SharedPreferences.getInstance(),
      api: KaabilApi(baseUrl: 'http://localhost', client: client),
    );
    await state.setLang('en');
    await state.restore();
    await state.login('+919000400001');
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Review vacancy'));
    await tester.pumpAndSettle();
    expect(find.text('Five thousand per month'), findsOneWidget);
    final pay = find.widgetWithText(TextFormField, 'Pay in rupees');
    await tester.enterText(pay, '6000');
    await tester.tap(find.text('Confirm and publish'));
    await tester.pumpAndSettle();
    expect(confirmed?['pay'], 6000);
    expect(find.text('Published'), findsOneWidget);
  });
}
