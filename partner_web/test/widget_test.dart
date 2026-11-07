import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:kaabil_partner_web/app/session.dart';
import 'package:kaabil_partner_web/main.dart';
import 'package:kaabil_partner_web/ui/rule_builder.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  testWidgets('signed-out users land on the login page', (tester) async {
    tester.view.physicalSize = const Size(1400, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    SharedPreferences.setMockInitialValues({});
    final session = Session(await SharedPreferences.getInstance());

    await tester.pumpWidget(PartnerPortal(session: session));
    await tester.pumpAndSettle();

    expect(find.text('Kaabil Partner Portal'), findsOneWidget);
    expect(find.text('Send code'), findsOneWidget);
    expect(find.text('Verify a credential without signing in'), findsOneWidget);
  });

  testWidgets('a saved session opens the dashboard shell', (tester) async {
    tester.view.physicalSize = const Size(1400, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    SharedPreferences.setMockInitialValues({
      'kaabil.server': 'http://127.0.0.1:1',
      'kaabil.token': 't',
      'kaabil.user': '{"id":"u1","role":"admin","name":"District Admin","lang":"hi","district":"Pune"}',
    });
    final session = Session(await SharedPreferences.getInstance());

    await tester.pumpWidget(PartnerPortal(session: session));
    await tester.pump();

    expect(find.text('Namaste, District Admin'), findsOneWidget);
    expect(find.text('Review queue'), findsOneWidget); // admin-only nav item
  });

  test('describeRule matches the server wording', () {
    expect(describeRule(null), 'anyone can apply');
    expect(
      describeRule({'and': [
        {'in': [{'var': 'class'}, [10, 11, 12]]},
        {'==': [{'var': 'gender'}, 'female']},
      ]}),
      'class is one of 10, 11, 12 and gender is Female',
    );
    expect(formatInr(6000), '₹6,000');
  });
}
