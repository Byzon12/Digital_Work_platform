// This is a basic Flutter widget test.
//
// To perform an interaction with a widget in your test, use the WidgetTester
// utility in the flutter_test package. For example, you can send tap and scroll
// gestures. You can also use WidgetTester to find child widgets in the widget
// tree, read text, and verify that the values of widget properties are correct.

import 'package:flutter_test/flutter_test.dart';
import 'package:digital_work_platform/main.dart';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  testWidgets('DWP mobile app opens its marketplace shell',
      (WidgetTester tester) async {
    SharedPreferences.setMockInitialValues({});
    await http.runWithClient(() async {
      await tester.pumpWidget(const DigitalWorkPlatformApp());
      await tester.pumpAndSettle();
    }, () => MockClient((_) async => http.Response('{\"results\":[]}', 200)));

    expect(find.text('DWP'), findsOneWidget);
    expect(find.text('Digital Work Platform'), findsOneWidget);
  });
}
