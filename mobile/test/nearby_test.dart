import 'dart:convert';
import 'package:digital_work_platform/main.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:geolocator/geolocator.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

class TestLocation extends GeolocatorPlatform {
  bool allowed = false;
  @override
  Future<bool> isLocationServiceEnabled() async => true;
  @override
  Future<LocationPermission> checkPermission() async => allowed
      ? LocationPermission.whileInUse
      : LocationPermission.deniedForever;
  @override
  Future<Position> getCurrentPosition(
          {LocationSettings? locationSettings}) async =>
      Position(
          latitude: -1.29,
          longitude: 36.82,
          timestamp: DateTime.now(),
          accuracy: 10,
          altitude: 0,
          altitudeAccuracy: 0,
          heading: 0,
          headingAccuracy: 0,
          speed: 0,
          speedAccuracy: 0);
}

void main() {
  testWidgets('Dark mode persists and switches back to light', (tester) async {
    SharedPreferences.setMockInitialValues({'dwp.appearance': 'dark'});
    await http.runWithClient(() async {
      await tester.pumpWidget(const DigitalWorkPlatformApp());
      await tester.pumpAndSettle();
      expect(Theme.of(tester.element(find.byType(Scaffold))).brightness,
          Brightness.dark);
      await tester.tap(find.byTooltip('Use light mode'));
      await tester.pumpAndSettle();
      expect(Theme.of(tester.element(find.byType(Scaffold))).brightness,
          Brightness.light);
      expect(
          (await SharedPreferences.getInstance()).getString('dwp.appearance'),
          'light');
      await tester.pumpWidget(const SizedBox.shrink());
    }, () => MockClient((_) async => http.Response('{"results":[]}', 200)));
  });

  for (final mode in ['onsite', 'hybrid']) {
    testWidgets('Employer posts $mode work from dashboard', (tester) async {
      SharedPreferences.setMockInitialValues({'access': 'employer'});
      final previous = GeolocatorPlatform.instance;
      GeolocatorPlatform.instance = TestLocation()..allowed = true;
      addTearDown(() => GeolocatorPlatform.instance = previous);
      Map<String, dynamic>? post;
      bool funded = false;
      await http.runWithClient(() async {
        await tester.pumpWidget(const DigitalWorkPlatformApp());
        await tester.pumpAndSettle();
        expect(find.text('Find on-site work within 500 m'), findsNothing);
        await tester.tap(find.text('Post hyperlocal work'));
        await tester.pumpAndSettle();
        expect(find.text('Hyperlocal (on-site)'), findsOneWidget);
        if (mode == 'hybrid') {
          await tester.tap(find.text('Hyperlocal (on-site)'));
          await tester.pumpAndSettle();
          await tester.tap(find.text('Hybrid').last);
          await tester.pumpAndSettle();
        }
        final fields = find.descendant(
            of: find.byType(AlertDialog), matching: find.byType(TextField));
        await tester.enterText(fields.at(0), 'Sort boxes');
        await tester.enterText(fields.at(1), 'Sort the stock by size');
        await tester.enterText(fields.at(2), '150');
        await tester.tap(find.text('Create and reserve mock budget'));
        await tester.pumpAndSettle();
        if (mode == 'onsite') {
          await tester.tap(find.text('Confirm actual worksite'));
          await tester.pumpAndSettle();
        }
        expect(post?['work_mode'], mode);
        expect(post?['latitude'], mode == 'onsite' ? -1.29 : null);
        expect(post?['longitude'], mode == 'onsite' ? 36.82 : null);
        expect(funded, isTrue);
        await tester.pumpWidget(const SizedBox.shrink());
      },
          () => MockClient((request) async {
                final path = request.url.path;
                Object response = {'results': []};
                if (path.endsWith('/payment-mode/'))
                  response = {'payment_mode': 'mock'};
                if (path.endsWith('/me/'))
                  response = {'id': 2, 'account_type': 'employer'};
                if (path.endsWith('/wallet/')) response = [];
                if (path.endsWith('/memberships/'))
                  response = {
                    'results': [
                      {
                        'organization': 4,
                        'organization_name': 'Studio',
                        'role': 'owner',
                        'is_active': true
                      }
                    ]
                  };
                if (path.endsWith('/categories/'))
                  response = {
                    'results': [
                      {'id': 3, 'name': 'Services'}
                    ]
                  };
                if (path.endsWith('/listings/') && request.method == 'POST') {
                  post = jsonDecode(request.body) as Map<String, dynamic>;
                  response = {'id': 12};
                }
                if (path.endsWith('/listings/12/fund/')) funded = true;
                return http.Response(jsonEncode(response), 200);
              }));
    });
  }

  for (final valid in [false, true]) {
    testWidgets('Startup with expired access and refresh valid=$valid',
        (tester) async {
      SharedPreferences.setMockInitialValues(
          {'access': 'expired', 'refresh': 'saved'});
      var refreshes = 0;
      var loaded = false;
      await http.runWithClient(() async {
        await tester.pumpWidget(const DigitalWorkPlatformApp());
        await tester.pumpAndSettle();
        expect(refreshes, 1);
        expect(loaded, valid);
        expect(
            find.text('Sign in again'), valid ? findsNothing : findsOneWidget);
        final prefs = await SharedPreferences.getInstance();
        expect(prefs.getString('refresh'), valid ? 'rotated' : null);
        await tester.pumpWidget(const SizedBox.shrink());
      },
          () => MockClient((request) async {
                final path = request.url.path;
                if (path.endsWith('/token/refresh/')) {
                  refreshes++;
                  return http.Response('{"access":"fresh","refresh":"rotated"}',
                      valid ? 200 : 401);
                }
                if (request.headers['Authorization'] == 'Bearer expired') {
                  expect(path.endsWith('/me/'), isTrue);
                  return http.Response('{}', 401);
                }
                if (path.endsWith('/me/'))
                  return http.Response('{"id":1,"account_type":"worker"}', 200);
                if (path.endsWith('/wallet/')) return http.Response('[]', 200);
                if (path.endsWith('/assignments/')) loaded = true;
                return http.Response('{"results":[]}', 200);
              }));
    });
  }

  testWidgets(
      'Worker can retry location and distinguish no jobs from a nearby match',
      (tester) async {
    final original = GeolocatorPlatform.instance;
    final location = TestLocation();
    GeolocatorPlatform.instance = location;
    addTearDown(() => GeolocatorPlatform.instance = original);
    SharedPreferences.setMockInitialValues({'access': 'worker'});
    final searches = <Uri>[];
    await http.runWithClient(() async {
      await tester.pumpWidget(const DigitalWorkPlatformApp());
      await tester.pumpAndSettle();
      await tester.tap(find.text('Explore'));
      await tester.pumpAndSettle();
      final search = find.text('Find on-site work within 500 m');
      await tester.tap(search);
      await tester.pumpAndSettle();
      expect(find.text('Settings'), findsOneWidget);
      expect(searches, isEmpty);
      location.allowed = true;
      await tester.pump(const Duration(seconds: 5));
      await tester.pumpAndSettle();
      await tester.tap(search);
      await tester.pumpAndSettle();
      expect(find.textContaining('No open jobs nearby'), findsOneWidget);
      expect(searches.single.queryParameters,
          {'latitude': '-1.29', 'longitude': '36.82', 'work_mode': 'onsite'});
      Navigator.pop(tester.element(find.textContaining('No open jobs nearby')));
      await tester.pumpAndSettle();
      await tester.tap(search);
      await tester.pumpAndSettle();
      expect(find.text('Sort boxes'), findsOneWidget);
      await tester.pumpWidget(const SizedBox.shrink());
    },
        () => MockClient((request) async {
              final url = request.url;
              Object body = {'results': []};
              if (url.path.endsWith('/me/'))
                body = {'account_type': 'worker', 'id': 1};
              if (url.path.endsWith('/wallet/')) body = [];
              if (url.queryParameters['work_mode'] == 'onsite') {
                searches.add(url);
                if (searches.length == 2)
                  body = {
                    'results': [
                      {
                        'title': 'Sort boxes',
                        'id': 8,
                        'description': 'Warehouse',
                        'work_mode': 'onsite',
                        'currency': 'KES',
                        'compensation_minor': 10000,
                        'access_mode': 'application'
                      }
                    ]
                  };
              }
              return http.Response(jsonEncode(body), 200);
            }));
  });
}
