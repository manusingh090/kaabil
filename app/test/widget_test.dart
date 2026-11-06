import 'package:flutter_test/flutter_test.dart';

import 'package:kaabil_app/main.dart';

void main() {
  testWidgets('home shows the three voice buttons', (tester) async {
    await tester.pumpWidget(const KaabilApp());

    expect(find.text('Know me'), findsOneWidget);
    expect(find.text('Plan my path'), findsOneWidget);
    expect(find.text('Find money'), findsOneWidget);
  });
}
