// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:kaabil_partner_web/app/session.dart';
import 'package:kaabil_partner_web/main.dart';
import 'package:kaabil_partner_web/ui/rule_builder.dart';
import 'package:kaabil_partner_web/ui/shell.dart';
import 'package:shared_preferences/shared_preferences.dart';

// Capabilities exactly as the server returns them (app.core.roles.PARTNER_CAPABILITIES).
const _base = ['catalog', 'suggest_fix', 'verify_credentials'];
final _users = {
  'panchayat': UserInfo(id: 'p', role: 'partner', name: 'GP', lang: 'hi', partnerType: 'panchayat',
      capabilities: {..._base, 'post_missions', 'mission_templates', 'scheme_checker'}),
  'ngo': UserInfo(id: 'n', role: 'partner', name: 'NGO', lang: 'hi', partnerType: 'ngo',
      capabilities: {..._base, 'post_missions', 'mission_templates', 'post_listings', 'scheme_checker', 'outreach_camp'}),
  'employer': UserInfo(id: 'e', role: 'partner', name: 'Mill', lang: 'hi', partnerType: 'employer',
      capabilities: {..._base, 'post_listings', 'talent_pool'}),
};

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

  testWidgets('an admin session opens the district dashboard with admin menus', (tester) async {
    tester.view.physicalSize = const Size(1400, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    SharedPreferences.setMockInitialValues({
      'kaabil.server': 'http://127.0.0.1:1',
      'kaabil.token': 't',
      'kaabil.user': '{"id":"u1","role":"admin","name":"District Admin","lang":"hi","district":"Pune",'
          '"capabilities":["review_changes","admin_tools","district_stats","post_missions","post_listings",'
          '"scheme_checker","talent_pool","verify_credentials","catalog","suggest_fix"]}',
    });
    final session = Session(await SharedPreferences.getInstance());

    await tester.pumpWidget(PartnerPortal(session: session));
    await tester.pump();

    expect(find.text('Namaste, District Admin'), findsOneWidget);
    expect(find.text('Review queue'), findsOneWidget);
    expect(find.text('Talent pool'), findsWidgets);

    // Session expiring while a page is open: must land on login without any null-user build errors.
    await session.signOut();
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    expect(find.text('Send code'), findsOneWidget);
  });

  test('each organisation type gets its own menu', () {
    List<String> labels(String type) => navFor(_users[type]!).map((i) => i.label).toList();

    expect(labels('panchayat'), ['Dashboard', 'Village tasks', 'Scheme help', 'Verify credential', 'Catalog', 'Suggest a fix', 'Settings']);
    expect(labels('ngo'), ['Dashboard', 'Outreach camp', 'Gaon Missions', 'Internships & openings', 'Catalog', 'Suggest a fix',
        'Verify credential', 'Settings']);
    expect(labels('employer'), ['Dashboard', 'Openings', 'Talent pool', 'Verify candidate', 'Catalog', 'Suggest a fix', 'Settings']);
    expect(labels('panchayat'), isNot(contains('Openings')));
    expect(labels('employer'), isNot(contains('Gaon Missions')));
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
