// This is a basic Flutter widget test.
//
// To perform an interaction with a widget in your test, use the WidgetTester
// utility in the flutter_test package. For example, you can send tap and scroll
// gestures. You can also use WidgetTester to find child widgets in the widget
// tree, read text, and verify that the values of widget properties are correct.

import 'package:flutter_test/flutter_test.dart';
import 'package:digital_work_platform/main.dart';

void main() {
  testWidgets('DWP mobile app opens its marketplace shell', (WidgetTester tester) async {
    await tester.pumpWidget(const DigitalWorkPlatformApp());
    await tester.pump(const Duration(milliseconds: 100));

    expect(find.text('DWP'), findsOneWidget);
    expect(find.text('Digital Work Platform'), findsOneWidget);
  });
}
