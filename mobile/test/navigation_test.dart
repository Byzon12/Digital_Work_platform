import 'dart:convert';
import 'package:digital_work_platform/main.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  for (final employer in [false, true]) {
    final role = employer ? 'employer' : 'worker';
    testWidgets('$role restores only authorized navigation', (tester) async {
      const key = 'dwp.navigation.v1';
      SharedPreferences.setMockInitialValues({'access': 'test'});
      var id = 1;
      var manager = true;
      final title =
          employer ? 'Projects and milestones' : 'Active and recent tasks';
      Future<void> restart() async {
        await tester.pumpWidget(const SizedBox.shrink());
        await tester.pumpWidget(const DigitalWorkPlatformApp());
        await tester.pumpAndSettle();
      }

      await http.runWithClient(() async {
        await restart();
        await tester.tap(find.text(employer ? 'Projects' : 'Tasks').last);
        await tester.pumpAndSettle();
        expect(find.text(title), findsOneWidget);
        tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
        tester.binding
            .handleAppLifecycleStateChanged(AppLifecycleState.resumed);
        await tester.pumpAndSettle();
        expect(find.text(title), findsOneWidget);
        await restart();
        expect(find.text(title), findsOneWidget);
        if (employer) {
          manager = false;
        } else {
          id++;
        }
        await restart();
        expect(find.text(title), findsNothing);
        final prefs = await SharedPreferences.getInstance();
        expect(jsonDecode(prefs.getString(key)!)['id'], id);
        await tester.tap(find.byTooltip('Log out'));
        await tester.pumpAndSettle();
        expect(prefs.containsKey(key), isFalse);
        await tester.pumpWidget(const SizedBox.shrink());
      },
          () => MockClient((request) async {
                final path = request.url.path;
                Object data = {'results': []};
                if (path.endsWith('/me/'))
                  data = {'id': id, 'account_type': role};
                if (path.endsWith('/wallet/')) data = [];
                if (path.endsWith('/memberships/') && employer && manager) {
                  data = {
                    'results': [
                      {
                        'role': 'owner',
                        'is_active': true,
                        'organization': 1,
                        'organization_name': 'Example'
                      }
                    ]
                  };
                }
                return http.Response(jsonEncode(data), 200);
              }));
    });
  }
}
