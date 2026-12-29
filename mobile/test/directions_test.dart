import 'package:digital_work_platform/locations.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('Only supported routes appear and arrival sends a new fix',
      (tester) async {
    var fixes = 0;
    Map<String, dynamic>? arrival;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: Directions({
      'id': 7,
      'travel_state': 'en_route',
      'terms_snapshot': {'latitude': 1.0, 'longitude': 2.0}
    }, () async {
      fixes++;
      return {'latitude': 1.0, 'longitude': 2.0, 'accuracy': 4.0};
    }, (path, method, body) async {
      if (path.endsWith('attendance/')) {
        arrival = body;
        return {};
      }
      if (body['mode'] != 'WALK') throw Exception('Unavailable');
      return {'duration': '120s', 'distanceMeters': 125};
    }, () async {})))));
    expect(fixes, 0);
    await tester.tap(find.text('Get Directions'));
    await tester.pumpAndSettle();
    expect(find.text('walking'), findsOneWidget);
    expect(find.text('driving'), findsNothing);
    expect(find.textContaining('125 m / 2 min'), findsOneWidget);
    await tester.tap(find.text('Confirm Arrival'));
    await tester.pumpAndSettle();
    expect(fixes, 2);
    expect(arrival?['accuracy'], 4.0);
    expect(arrival?['action'], 'arrive');
  });
}
