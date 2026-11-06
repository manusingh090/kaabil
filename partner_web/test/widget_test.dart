import 'package:flutter_test/flutter_test.dart';

import 'package:kaabil_partner_web/main.dart';

void main() {
  testWidgets('partner portal renders its title', (tester) async {
    await tester.pumpWidget(const PartnerPortal());

    expect(find.text('Kaabil Partner Portal'), findsOneWidget);
  });
}
