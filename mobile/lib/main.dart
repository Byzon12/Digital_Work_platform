import 'dart:async';
import 'package:geolocator/geolocator.dart';
import 'dart:convert';
import 'locations.dart';
import 'dart:math' as math;
import 'package:flutter/foundation.dart'
    show defaultTargetPlatform, TargetPlatform;
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';
import 'package:intl/intl.dart';

const apiBase = String.fromEnvironment('DWP_API_URL',
    defaultValue: 'http://10.0.2.2:8000/api/v1');
const primaryBlue = Color(0xFF2563EB);
const dwpDeviceOptions = <Map<String, String>>[
  {'id': 'desktop', 'label': 'Desktop computer'},
  {'id': 'laptop', 'label': 'Laptop'},
  {'id': 'android_phone', 'label': 'Android smartphone'},
  {'id': 'iphone', 'label': 'iPhone'},
  {'id': 'tablet', 'label': 'Tablet'},
  {'id': 'webcam', 'label': 'Webcam'},
  {'id': 'microphone', 'label': 'Microphone'},
  {'id': 'headphones', 'label': 'Headphones'},
  {'id': 'external_monitor', 'label': 'External monitor'},
  {'id': 'stable_internet', 'label': 'Stable internet connection'},
];

void main() => runApp(const DigitalWorkPlatformApp());

class DwpBrandMark extends StatelessWidget {
  const DwpBrandMark({super.key, this.size = 32});
  final double size;

  @override
  Widget build(BuildContext context) => ClipRRect(
        borderRadius: BorderRadius.circular(size * .22),
        child: Image.asset(
          'assets/dwp_launcher_icon_source.png',
          width: size,
          height: size,
          fit: BoxFit.cover,
          semanticLabel: 'DWP Digital Work Platform',
        ),
      );
}

class DwpBrandLockup extends StatelessWidget {
  const DwpBrandLockup({super.key, this.compact = false});
  final bool compact;

  @override
  Widget build(BuildContext context) => Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const DwpBrandMark(size: 34),
          const SizedBox(width: 9),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              const Text('DWP',
                  style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
              if (!compact)
                const Text('Digital Work Platform',
                    style: TextStyle(fontSize: 9, color: Color(0xFF64748B))),
            ],
          ),
        ],
      );
}

class DigitalWorkPlatformApp extends StatefulWidget {
  const DigitalWorkPlatformApp({super.key});

  @override
  State<DigitalWorkPlatformApp> createState() => _DwpAppState();
}

class _DwpAppState extends State<DigitalWorkPlatformApp> {
  ThemeMode mode = ThemeMode.system;
  bool restored = false;

  @override
  void initState() {
    super.initState();
    SharedPreferences.getInstance().then((prefs) {
      if (mounted && !restored)
        setAppearance(prefs.getString('dwp.appearance') ?? 'system');
    });
  }

  void setAppearance(String name) {
    restored = true;
    final next = ThemeMode.values
        .firstWhere((m) => m.name == name, orElse: () => ThemeMode.system);
    if (mode != next && mounted) setState(() => mode = next);
  }

  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'DWP · Digital Work Platform',
        debugShowCheckedModeBanner: false,
        themeMode: mode,
        darkTheme: ThemeData(
          colorScheme: ColorScheme.fromSeed(
                  seedColor: primaryBlue, brightness: Brightness.dark)
              .copyWith(
            primary: const Color(0xFF94BAFF),
            surface: const Color(0xFF182337),
            surfaceContainer: const Color(0xFF20314B),
            onSurface: const Color(0xFFEDF3FF),
            onSurfaceVariant: const Color(0xFFBCCAE1),
          ),
          scaffoldBackgroundColor: const Color(0xFF0C1424),
          fontFamily: 'Roboto',
          useMaterial3: true,
        ),
        theme: ThemeData(
            colorScheme: ColorScheme.fromSeed(seedColor: primaryBlue),
            scaffoldBackgroundColor: const Color(0xFFF8FAFC),
            useMaterial3: true,
            fontFamily: 'Roboto'),
        home: const MarketplaceScreen(),
      );
}

class Listing {
  const Listing(
      {required this.id,
      required this.title,
      required this.company,
      required this.description,
      this.requirements = '',
      this.area = '',
      this.distance,
      required this.currency,
      required this.compensation,
      required this.mode,
      required this.access,
      required this.status,
      required this.escrowStatus,
      this.deviceRequirements = const <String, dynamic>{}});
  final int id;
  final String title;
  final String company;
  final String description;
  final String requirements;
  final String area;
  final int? distance;
  final String currency;
  final int compensation;
  final String mode;
  final String access;
  final String status;
  final String? escrowStatus;
  final Map<String, dynamic> deviceRequirements;
  factory Listing.fromJson(Map<String, dynamic> json) => Listing(
      id: json['id'] as int,
      title: json['title'] as String,
      company: json['organization_name'] as String? ?? 'Organization',
      description: json['description'] as String,
      area: json['location'] ?? '',
      distance: json['distance_band_m'],
      requirements: json['requirements'] as String? ?? '',
      currency: json['currency'] as String,
      compensation: json['compensation_minor'] as int,
      mode: json['work_mode'] as String,
      access: json['access_mode'] as String,
      status: json['status'] as String? ?? 'open',
      escrowStatus: json['escrow_status'] as String?,
      deviceRequirements: json['device_requirements'] is Map
          ? Map<String, dynamic>.from(json['device_requirements'] as Map)
          : const <String, dynamic>{});
  String get pay {
    const zeroDigits = {
      'BIF',
      'CLP',
      'DJF',
      'GNF',
      'ISK',
      'JPY',
      'KMF',
      'KRW',
      'PYG',
      'RWF',
      'UGX',
      'VND',
      'VUV',
      'XAF',
      'XOF',
      'XPF'
    };
    const threeDigits = {'BHD', 'IQD', 'JOD', 'KWD', 'LYD', 'OMR', 'TND'};
    final digits = zeroDigits.contains(currency)
        ? 0
        : (threeDigits.contains(currency) ? 3 : 2);
    return NumberFormat.currency(
            locale: 'en_KE', name: currency, decimalDigits: digits)
        .format(compensation / math.pow(10, digits));
  }
}

class MarketplaceScreen extends StatefulWidget {
  const MarketplaceScreen({super.key});
  @override
  State<MarketplaceScreen> createState() => _MarketplaceScreenState();
}

class _MarketplaceScreenState extends State<MarketplaceScreen>
    with WidgetsBindingObserver {
  static const navKey = 'dwp.navigation.v1';
  static const employerScreens = [
    'Overview',
    'Projects',
    'Talent',
    'Applications',
    'Submissions',
    'Returned work',
    'Workforce',
    'Finance',
    'Messages',
    'Settings',
  ];
  final searchController = TextEditingController();
  SharedPreferences? navStore;
  bool restorePending = true;

  void _rememberScreen() {
    if (token == null || userId == null || restorePending) return;
    navStore?.setString(
        navKey,
        jsonEncode({
          'id': userId,
          'role': employerMode ? 'employer' : 'worker',
          'tab': tab,
          'filter': taskFilter,
          'section': employerSection,
          'search': search,
        }));
  }

  void _navigate(VoidCallback change) {
    setState(change);
    _rememberScreen();
  }

  // Called only after /me/ and active memberships have been fetched.
  void _restoreScreen() {
    final manager = memberships.any((m) =>
        m['is_active'] == true && ['owner', 'manager'].contains(m['role']));
    if (restorePending) {
      restorePending = false;
      tab = 1;
      employerSection = 'Overview';
      search = '';
      Map<String, dynamic> saved = {};
      try {
        final raw = jsonDecode(navStore?.getString(navKey) ?? '{}');
        if (raw is Map<String, dynamic>) saved = raw;
      } on FormatException {
        navStore?.remove(navKey);
      }
      if (saved['id'] == userId &&
          saved['role'] == (employerMode ? 'employer' : 'worker')) {
        if (filters.containsKey(saved['filter'])) taskFilter = saved['filter'];
        final index = saved['tab'];
        if (index is int && index >= 0 && index <= (employerMode ? 1 : 5))
          tab = index;
        if (employerMode && employerScreens.contains(saved['section'])) {
          employerSection = saved['section'] as String;
        }
        if (saved['search'] is String) search = saved['search'];
      }
      searchController.text = search;
    }
    if (employerMode &&
        !manager &&
        !['Settings', 'Overview'].contains(employerSection)) {
      employerSection = 'Overview';
    }
    _rememberScreen();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed) {
      _rememberScreen();
    } else if (mounted &&
        token != null &&
        !workspaceLoading &&
        userId != null) {
      unawaited(_loadWorkspace());
    }
  }

  List<Listing> listings = [];
  bool loading = true;
  String? error;
  String? token;
  String search = '';
  int tab = 0;
  bool workspaceLoading = false;
  bool sessionExpired = false;
  String? workspaceError;
  int sessionGeneration = 0;
  bool employerMode = false;
  String paymentMode = 'unknown';
  String employerSection = 'Overview';
  int? userId;
  Map<String, dynamic>? workerPerformance;
  final Set<int> reviewSubmitting = <int>{};
  Future<String?>? refreshInFlight;
  Timer? clientTelemetryTimer;
  Timer? notificationsTimer;
  Stopwatch clientUptime = Stopwatch();
  String? clientTelemetrySessionId;
  int? lastClientApiLatencyMs;
  bool accountSettingsLoading = false;
  bool accountSettingsSaving = false;
  bool accountPasswordSaving = false;
  Map<String, dynamic> accountSettings = {};
  Map<String, dynamic> accountPreferences = {
    'theme': 'system',
    'language': 'en',
    'timezone': 'Africa/Nairobi',
    'profile_visibility': 'platform',
    'discoverable': true,
    'notifications': {
      'applications': true,
      'assignments': true,
      'messages': true,
      'payments': true,
      'product_updates': false,
    },
  };
  final displayNameController = TextEditingController();
  final firstNameController = TextEditingController();
  final lastNameController = TextEditingController();
  final emailController = TextEditingController();
  final phoneNumberController = TextEditingController();
  final currentPasswordController = TextEditingController();
  final newPasswordController = TextEditingController();
  final confirmPasswordController = TextEditingController();
  void Function(FlutterErrorDetails)? previousFlutterErrorHandler;
  void Function(FlutterErrorDetails)? telemetryFlutterErrorHandler;
  List<Map<String, dynamic>> applications = [],
      assignments = [],
      submissions = [],
      wallets = [],
      memberships = [],
      ledger = [],
      notifications = [];
  final GlobalKey opportunitiesKey = GlobalKey();
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    previousFlutterErrorHandler = FlutterError.onError;
    telemetryFlutterErrorHandler = (details) {
      previousFlutterErrorHandler?.call(details);
      unawaited(_sendClientTelemetry(
          eventType: 'crash',
          errorType: details.exception.runtimeType.toString()));
    };
    FlutterError.onError = telemetryFlutterErrorHandler;
    _load();
  }

  @override
  void dispose() {
    clientTelemetryTimer?.cancel();
    notificationsTimer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    searchController.dispose();
    displayNameController.dispose();
    firstNameController.dispose();
    lastNameController.dispose();
    emailController.dispose();
    phoneNumberController.dispose();
    currentPasswordController.dispose();
    newPasswordController.dispose();
    confirmPasswordController.dispose();
    if (identical(FlutterError.onError, telemetryFlutterErrorHandler)) {
      FlutterError.onError = previousFlutterErrorHandler;
    }
    super.dispose();
  }

  Future<void> _load() async {
    try {
      try {
        final config = await http.get(Uri.parse('$apiBase/payment-mode/'));
        if (config.statusCode < 400) {
          final data = jsonDecode(config.body) as Map<String, dynamic>;
          paymentMode = data['payment_mode'] as String? ?? 'unknown';
        }
      } catch (_) {}
      final prefs = await SharedPreferences.getInstance();
      if (!mounted) return;
      navStore = prefs;
      token = prefs.getString('access');
      final response = await http.get(Uri.parse('$apiBase/listings/'));
      if (response.statusCode >= 400)
        throw Exception('Could not load opportunities.');
      final body = jsonDecode(response.body) as Map<String, dynamic>;
      setState(() {
        listings = (body['results'] as List)
            .map((item) => Listing.fromJson(item as Map<String, dynamic>))
            .toList();
        loading = false;
      });
    } catch (e) {
      if (mounted)
        setState(() {
          error = e.toString();
          loading = false;
        });
    }
    if (mounted && token != null) await _loadWorkspace();
  }

  Future<bool?> _chooseAccountType(String action) => showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
            title: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const DwpBrandLockup(),
                const SizedBox(height: 14),
                Text(action == 'login' ? 'Welcome back!' : 'Join us today'),
              ],
            ),
            content: Column(mainAxisSize: MainAxisSize.min, children: [
              Text(action == 'login'
                  ? 'Choose how you want to log in.'
                  : 'Choose your account type.'),
              const SizedBox(height: 10),
              ListTile(
                  leading: const Icon(Icons.person_outline, color: primaryBlue),
                  title: Text(
                      '${action == 'login' ? 'Log in' : 'Register'} as Jobseeker / Worker'),
                  subtitle: const Text(
                      'Find opportunities, complete tasks and earn money.'),
                  onTap: () => Navigator.pop(context, false)),
              ListTile(
                  leading:
                      const Icon(Icons.business_outlined, color: primaryBlue),
                  title: Text(
                      '${action == 'login' ? 'Log in' : 'Register'} as Employer'),
                  subtitle: const Text('Hire talent and manage work.'),
                  onTap: () => Navigator.pop(context, true)),
            ]),
            actions: [
              TextButton(
                  onPressed: () => Navigator.pop(context),
                  child: const Text('Cancel'))
            ],
          ));

  Future<void> _logout({bool expired = false}) async {
    if (expired) _rememberScreen();
    restorePending = true;
    sessionGeneration++;
    token = null;
    clientTelemetryTimer?.cancel();
    notificationsTimer?.cancel();
    notificationsTimer = null;
    clientTelemetrySessionId = null;
    clientUptime = Stopwatch();
    final prefs = await SharedPreferences.getInstance();
    if (!expired) await prefs.remove(navKey);
    await prefs.remove('access');
    await prefs.remove('refresh');
    if (!mounted) return;
    setState(() {
      taskFilter = 'All Tasks';
      visibility = null;
      sessionExpired = expired;
      workspaceError = null;
      userId = null;
      employerSection = 'Overview';
      search = '';
      searchController.clear();
      notifications = [];
      wallets = [];
      memberships = [];
      ledger = [];
      workerPerformance = null;
      _syncVersion++;
      listings.removeWhere(
          (item) => item.mode == 'onsite' || item.status != 'open');
      assignments = [];
      applications = [];
      submissions = [];
      tab = 0;
      employerMode = false;
      accountSettings = {};
    });
  }

  Future<void> _login() async {
    final employer = await _chooseAccountType('login');
    if (employer == null || !mounted) return;
    final email = TextEditingController();
    final password = TextEditingController();
    final credentials = await showDialog<List<String>>(
        context: context,
        builder: (context) => AlertDialog(
              title: const DwpBrandLockup(),
              content: Column(mainAxisSize: MainAxisSize.min, children: [
                TextField(
                    controller: email,
                    decoration:
                        const InputDecoration(labelText: 'Email or username')),
                TextField(
                    controller: password,
                    obscureText: true,
                    decoration: const InputDecoration(labelText: 'Password'))
              ]),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(context),
                    child: const Text('Cancel')),
                FilledButton(
                    onPressed: () =>
                        Navigator.pop(context, [email.text, password.text]),
                    child: const Text('Sign in'))
              ],
            ));
    if (credentials == null || !mounted) return;
    try {
      final response = await http.post(
          Uri.parse('$apiBase/auth/${employer ? 'employer' : 'worker'}/token/'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode(
              {'username': credentials[0], 'password': credentials[1]}));
      if (response.statusCode >= 400) {
        final body = jsonDecode(response.body);
        throw Exception(body is Map && body['detail'] is String
            ? body['detail']
            : 'Check your sign-in details and try again.');
      }
      final body = jsonDecode(response.body) as Map<String, dynamic>;
      sessionGeneration++;
      sessionExpired = false;
      restorePending = true;
      token = body['access'] as String;
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString('access', token!);
      await prefs.setString('refresh', body['refresh'] as String);
      if (mounted)
        setState(() {
          tab = 1;
          employerMode = employer;
        });
      await _loadWorkspace();
    } catch (e) {
      if (mounted)
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.toString())));
    }
  }

  Future<void> _register() async {
    final employer = await _chooseAccountType('register');
    if (employer == null || !mounted) return;
    final name = TextEditingController();
    final username = TextEditingController();
    final email = TextEditingController();
    final password = TextEditingController();
    final values = await showDialog<List<String>>(
        context: context,
        builder: (context) => AlertDialog(
                title: const DwpBrandLockup(),
                content: SingleChildScrollView(
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                  TextField(
                      controller: name,
                      decoration:
                          const InputDecoration(labelText: 'Your name')),
                  TextField(
                      controller: username,
                      decoration: const InputDecoration(labelText: 'Username')),
                  TextField(
                      controller: email,
                      keyboardType: TextInputType.emailAddress,
                      decoration:
                          const InputDecoration(labelText: 'Email address')),
                  TextField(
                      controller: password,
                      obscureText: true,
                      decoration: const InputDecoration(
                          labelText: 'Password (10 characters minimum)'))
                ])),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(context),
                      child: const Text('Cancel')),
                  FilledButton(
                      onPressed: () => Navigator.pop(context, [
                            name.text,
                            username.text,
                            email.text,
                            password.text
                          ]),
                      child: const Text('Sign up'))
                ]));
    if (values == null || !mounted) return;
    try {
      final response = await http.post(Uri.parse('$apiBase/auth/register/'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'display_name': values[0],
            'username': values[1],
            'email': values[2],
            'password': values[3],
            'account_type': employer ? 'employer' : 'worker'
          }));
      if (response.statusCode >= 400) {
        final body = jsonDecode(response.body);
        final detail = body is Map
            ? body.values.expand((v) => v is List ? v : [v]).join(' ')
            : 'Could not create your account.';
        throw Exception(detail);
      }
      final pair = await http.post(
          Uri.parse('$apiBase/auth/${employer ? 'employer' : 'worker'}/token/'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({'username': values[2], 'password': values[3]}));
      if (pair.statusCode >= 400)
        throw Exception('Account created. Please sign in to continue.');
      final body = jsonDecode(pair.body) as Map<String, dynamic>;
      sessionGeneration++;
      sessionExpired = false;
      restorePending = true;
      token = body['access'] as String;
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString('access', token!);
      await prefs.setString('refresh', body['refresh'] as String);
      if (mounted)
        setState(() {
          tab = 1;
          employerMode = employer;
        });
      await _loadWorkspace();
    } catch (e) {
      if (mounted)
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.toString())));
    }
  }

  Future<Map<String, double>> _location() async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      throw LocationServiceDisabledException();
    }
    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
    }
    if (permission == LocationPermission.denied ||
        permission == LocationPermission.deniedForever) {
      throw Exception(
          'Allow DWP to use precise location while using the app. In app settings, choose Permissions > Location.');
    }
    final p = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
            accuracy: LocationAccuracy.high, timeLimit: Duration(seconds: 30)));
    return {
      'latitude': p.latitude,
      'longitude': p.longitude,
      'accuracy': p.accuracy
    };
  }

  bool _locating = false;

  Widget _nearbyButton() => OutlinedButton.icon(
      onPressed: _locating ? null : _nearby,
      icon: _locating
          ? const SizedBox.square(
              dimension: 16, child: CircularProgressIndicator(strokeWidth: 2))
          : const Icon(Icons.near_me),
      label: Text(_locating
          ? 'Finding your location...'
          : 'Find on-site work within 500 m'));

  Future<void> _nearby() async {
    if (_locating || token == null || employerMode) return;
    setState(() => _locating = true);
    try {
      final point = await _location();
      final page = await _authorizedGet(
          '/listings/?work_mode=onsite&latitude=${point["latitude"]}&longitude=${point["longitude"]}');
      final sites = _results(page).map(Listing.fromJson).toList();
      if (!mounted || token == null || employerMode) return;
      setState(() => _locating = false);
      final selected = await showModalBottomSheet<Listing>(
          context: context,
          showDragHandle: true,
          useSafeArea: true,
          builder: (sheet) => ListView(
                  shrinkWrap: true,
                  padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
                  children: [
                    Text('On-site work within 500 m',
                        style: Theme.of(sheet).textTheme.titleLarge),
                    const SizedBox(height: 12),
                    if (sites.isEmpty)
                      const Text(
                          'No open jobs nearby. Only funded jobs approved by DWP appear here. Check again later.'),
                    for (final item in sites)
                      Card(
                          child: ListTile(
                              title: Text(item.title),
                              subtitle: Text(
                                  '${item.company} / ${item.pay}\n${item.area} ${item.distance == null ? '' : 'Within ${item.distance} m / about ${(item.distance! / 75).ceil()} min walking (straight-line estimate)'}\n${item.description}'),
                              trailing: const Text('Apply'),
                              onTap: () => Navigator.pop(sheet, item))),
                  ]));
      if (mounted && selected != null) await _apply(selected);
    } catch (e) {
      if (!mounted) return;
      final disabled = e is LocationServiceDisabledException;
      final denied = e.toString().contains('Allow DWP');
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text(disabled
              ? 'Turn on device location and retry.'
              : e is TimeoutException
                  ? 'Location timed out. Move outdoors and retry.'
                  : e.toString()),
          action: disabled || denied
              ? SnackBarAction(
                  label: 'Settings',
                  onPressed: () {
                    if (disabled) {
                      Geolocator.openLocationSettings();
                    } else {
                      Geolocator.openAppSettings();
                    }
                  })
              : null));
    } finally {
      if (mounted) setState(() => _locating = false);
    }
  }

  Future<void> _attendance(int id, int? session) async {
    try {
      await _authorizedJson('/assignments/$id/attendance/', 'POST', {
        ...await _location(),
        'action': session == null ? 'in' : 'out',
        'session': session
      });
    } catch (e) {
      if (mounted)
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('$e')));
    }
    if (mounted) await _loadWorkspace();
  }

  Widget conversation(Map<String, dynamic> job) {
    final path = '/assignments/${job["id"]}/messages/';
    return TextButton.icon(
        icon: const Icon(Icons.chat_outlined),
        label: Text('Messages #${job["id"]}'),
        onPressed: () async {
          final controller = TextEditingController();
          final generation = sessionGeneration;
          var rows = _authorizedGet(path);
          var busy = false;
          String error = '';
          await showDialog<void>(
              context: context,
              builder: (ctx) => StatefulBuilder(
                  builder: (ctx, refresh) => AlertDialog(
                          title: Text('Assignment #${job["id"]}'),
                          content: SizedBox(
                              width: 400,
                              child: SingleChildScrollView(
                                  child: Column(
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                    FutureBuilder<dynamic>(
                                        future: rows,
                                        builder: (_, snap) {
                                          if (snap.hasError)
                                            return Text(snap.error.toString());
                                          if (!snap.hasData)
                                            return const CircularProgressIndicator();
                                          final items = _results(snap.data);
                                          return Column(children: [
                                            if (items.isEmpty)
                                              const Text('No messages yet.'),
                                            for (final row in items)
                                              ListTile(
                                                  title: Text(row['body']),
                                                  subtitle: Text(
                                                      '${row["mine"] ? "You" : "Other party"} / ${row["created_at"]}'))
                                          ]);
                                        }),
                                    TextField(
                                        controller: controller,
                                        maxLength: 2000,
                                        enabled: !busy,
                                        decoration: const InputDecoration(
                                            labelText: 'Message')),
                                    if (error.isNotEmpty) Text(error)
                                  ]))),
                          actions: [
                            TextButton(
                                onPressed: () => Navigator.pop(ctx),
                                child: const Text('Close')),
                            TextButton(
                                onPressed: busy
                                    ? null
                                    : () => refresh(
                                        () => rows = _authorizedGet(path)),
                                child: const Text('Refresh')),
                            FilledButton(
                                onPressed: busy
                                    ? null
                                    : () async {
                                        if (controller.text.trim().isEmpty ||
                                            generation != sessionGeneration)
                                          return;
                                        refresh(() {
                                          busy = true;
                                          error = '';
                                        });
                                        try {
                                          await _authorizedJson(path, 'POST',
                                              {'body': controller.text});
                                          if (ctx.mounted &&
                                              generation == sessionGeneration) {
                                            controller.clear();
                                            rows = _authorizedGet(path);
                                          }
                                        } catch (e) {
                                          error = e.toString();
                                        }
                                        if (ctx.mounted)
                                          refresh(() => busy = false);
                                      },
                                child: const Text('Send'))
                          ])));
          controller.dispose();
        });
  }

  Widget _attendanceLog(Map<String, dynamic> job) {
    String local(String value) =>
        DateTime.parse(value).toLocal().toString().split('.').first;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(
          'On-site / ${(job["active_time_seconds"] / 3600).toStringAsFixed(2)} completed hours'),
      if (job['terms_snapshot']?['latitude'] != null)
        Text(
            'Workplace ${job["terms_snapshot"]["latitude"]}, ${job["terms_snapshot"]["longitude"]}'),
      if (job['terms_snapshot']?['payment_model'] == 'hourly')
        Text(
            'KES ${job["terms_snapshot"]["hourly_rate_minor"] / 100} per hour, up to ${job["terms_snapshot"]["max_payable_hours"]} hours before platform fees'),
      for (final s in job['attendance'])
        Text(
            '${local(s["started_at"])} to ${s["ended_at"] == null ? "Checked in" : local(s["ended_at"])}')
    ]);
  }

  Future<void> _apply(Listing item) async {
    if (item.access == 'managed') {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('This opportunity is filled by employer assignment.')));
      return;
    }
    if (applications.any((application) => application['listing'] == item.id)) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('You already applied for this opportunity.')));
      return;
    }
    if (token == null) {
      await _login();
      return;
    }
    final requirements = item.deviceRequirements;
    final mandatory = (requirements['mandatory'] as List? ?? const [])
        .whereType<String>()
        .toSet();
    final alternatives = (requirements['alternatives'] as List? ?? const [])
        .whereType<List>()
        .map((group) => group.whereType<String>().toSet())
        .where((group) => group.isNotEmpty)
        .toList();
    final optional = (requirements['optional'] as List? ?? const [])
        .whereType<String>()
        .toSet();
    final hasDeviceRequirements =
        mandatory.isNotEmpty || alternatives.isNotEmpty || optional.isNotEmpty;
    var availableDevices = <String>[];
    if (hasDeviceRequirements) {
      final selected = <String>{};
      final confirmed = await showDialog<List<String>>(
          context: context,
          builder: (dialogContext) =>
              StatefulBuilder(builder: (dialogContext, setDialog) {
                final eligible = mandatory.every(selected.contains) &&
                    alternatives.every((group) => group.any(selected.contains));
                return AlertDialog(
                    title: const Text('Check your equipment'),
                    content: SizedBox(
                        width: 420,
                        child: SingleChildScrollView(
                            child: Column(
                                mainAxisSize: MainAxisSize.min,
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                              const Text(
                                  'Select the devices and equipment you can use for this work.'),
                              const SizedBox(height: 8),
                              ...dwpDeviceOptions.map((device) {
                                final id = device['id']!;
                                final isMandatory = mandatory.contains(id);
                                final isAlternative = alternatives
                                    .any((group) => group.contains(id));
                                final isOptional = optional.contains(id);
                                if (!isMandatory &&
                                    !isAlternative &&
                                    !isOptional) {
                                  return const SizedBox.shrink();
                                }
                                final type = isMandatory
                                    ? 'Required'
                                    : isAlternative
                                        ? 'One of the alternatives'
                                        : 'Optional';
                                return CheckboxListTile(
                                    dense: true,
                                    contentPadding: EdgeInsets.zero,
                                    value: selected.contains(id),
                                    title: Text(device['label']!),
                                    subtitle: Text(type),
                                    onChanged: (value) => setDialog(() {
                                          if (value == true) {
                                            selected.add(id);
                                          } else {
                                            selected.remove(id);
                                          }
                                        }));
                              }),
                              if (!eligible)
                                const Padding(
                                    padding: EdgeInsets.only(top: 6),
                                    child: Text(
                                        'Select every required device and at least one device from each alternative group.',
                                        style: TextStyle(
                                            color: Colors.red, fontSize: 12)))
                            ]))),
                    actions: [
                      TextButton(
                          onPressed: () => Navigator.pop(dialogContext),
                          child: const Text('Cancel')),
                      FilledButton(
                          onPressed: eligible
                              ? () => Navigator.pop(
                                  dialogContext, selected.toList())
                              : null,
                          child: const Text('Continue to apply'))
                    ]);
              }));
      if (confirmed == null) return;
      availableDevices = confirmed;
    }
    try {
      final response = await http.post(Uri.parse('$apiBase/applications/'),
          headers: {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer $token'
          },
          body: jsonEncode({
            'listing': item.id,
            if (item.mode == 'onsite') ...await _location(),
            'proposal': 'I am interested in this opportunity.',
            'available_devices': availableDevices
          }));
      final result = jsonDecode(response.body) as Map<String, dynamic>;
      if (response.statusCode >= 400) {
        final detail = result['detail'] ??
            result.values
                .expand((value) => value is List ? value : [value])
                .join(' ');
        throw Exception('Could not send application: $detail');
      }
      if (mounted) setState(() => applications = [result, ...applications]);
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text(
                'Application sent. No payout number is needed to apply. Live payment details are requested when you submit work.')));
    } catch (e) {
      if (mounted)
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.toString())));
    }
  }

  String _deviceRequirementSummary(Listing item) {
    final requirements = item.deviceRequirements;
    final names = {
      for (final device in dwpDeviceOptions) device['id']!: device['label']!,
    };
    final mandatory = (requirements['mandatory'] as List? ?? const [])
        .whereType<String>()
        .map((id) => names[id] ?? id)
        .toList();
    final alternatives = (requirements['alternatives'] as List? ?? const [])
        .whereType<List>()
        .map((group) =>
            group.whereType<String>().map((id) => names[id] ?? id).join(' or '))
        .where((group) => group.isNotEmpty)
        .map((group) => '$group (one required)')
        .toList();
    return [...mandatory.map((name) => '$name required'), ...alternatives]
        .join(' · ');
  }

  Future<dynamic> _authorizedGet(String path) async {
    final sentToken = token;
    final generation = sessionGeneration;
    var response = await http.get(Uri.parse('$apiBase$path'),
        headers: {'Authorization': 'Bearer $token'});
    if (response.statusCode == 401) {
      final renewed = generation != sessionGeneration || token == null
          ? null
          : sentToken == token
              ? await _refreshAccessToken()
              : token;
      if (renewed != null && generation == sessionGeneration) {
        response = await http.get(Uri.parse('$apiBase$path'),
            headers: {'Authorization': 'Bearer $renewed'});
        if (response.statusCode == 401 && token == renewed) {
          await _logout(expired: true);
        }
      }
    }
    if (response.statusCode >= 400)
      throw Exception(response.statusCode == 401
          ? 'Your session expired. Please sign in again.'
          : 'Workspace request failed (${path.split('?').first}, ${response.statusCode}).');
    return jsonDecode(response.body);
  }

  Future<dynamic> _authorizedJson(
      String path, String method, Map<String, dynamic> body) async {
    final sentToken = token;
    final generation = sessionGeneration;
    final headers = {
      'Authorization': 'Bearer $token',
      'Content-Type': 'application/json'
    };
    final request = http.Request(method, Uri.parse('$apiBase$path'));
    request.headers.addAll(headers);
    request.body = jsonEncode(body);
    var result = await http.Response.fromStream(await request.send());
    if (result.statusCode == 401) {
      final renewed = generation != sessionGeneration || token == null
          ? null
          : sentToken == token
              ? await _refreshAccessToken()
              : token;
      if (renewed != null && generation == sessionGeneration) {
        final retry = http.Request(method, Uri.parse('$apiBase$path'));
        retry.headers.addAll({...headers, 'Authorization': 'Bearer $renewed'});
        retry.body = jsonEncode(body);
        result = await http.Response.fromStream(await retry.send());
        if (result.statusCode == 401 && token == renewed) {
          await _logout(expired: true);
        }
      }
    }
    final decoded = result.body.isEmpty
        ? <String, dynamic>{}
        : jsonDecode(result.body) as Map<String, dynamic>;
    if (result.statusCode >= 400) {
      final detail = decoded['detail'] ??
          decoded.values
              .expand((value) => value is List ? value : [value])
              .join(' ');
      throw Exception(detail.toString());
    }
    return decoded;
  }

  Future<void> _loadAccountSettings() async {
    if (token == null) return;
    setState(() => accountSettingsLoading = true);
    try {
      final value = (await _authorizedGet('/me/')) as Map<String, dynamic>;
      final preferences = value['preferences'] is Map<String, dynamic>
          ? value['preferences'] as Map<String, dynamic>
          : <String, dynamic>{};
      final defaults = Map<String, dynamic>.from(accountPreferences);
      final storedNotifications = preferences['notifications'];
      defaults.addAll(preferences);
      defaults['notifications'] = {
        ...Map<String, dynamic>.from(
            accountPreferences['notifications'] as Map),
        if (storedNotifications is Map)
          ...Map<String, dynamic>.from(storedNotifications),
      };
      if (!mounted) return;
      setState(() {
        accountSettings = value;
        accountPreferences = defaults;
        displayNameController.text = value['display_name'] as String? ?? '';
        firstNameController.text = value['first_name'] as String? ?? '';
        lastNameController.text = value['last_name'] as String? ?? '';
        emailController.text = value['email'] as String? ?? '';
        phoneNumberController.text = value['phone_number'] as String? ?? '';
      });
    } catch (error) {
      if (mounted)
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.toString())));
    } finally {
      if (mounted) setState(() => accountSettingsLoading = false);
    }
  }

  Future<void> _saveAccountProfile() async {
    setState(() => accountSettingsSaving = true);
    try {
      final saved = await _authorizedJson('/me/', 'PATCH', {
        'display_name': displayNameController.text.trim(),
        'first_name': firstNameController.text.trim(),
        'last_name': lastNameController.text.trim(),
        'email': emailController.text.trim(),
        'phone_number': phoneNumberController.text.trim(),
      });
      if (mounted)
        setState(() => accountSettings = saved as Map<String, dynamic>);
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Profile details saved.')));
    } catch (error) {
      if (mounted)
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.toString())));
    } finally {
      if (mounted) setState(() => accountSettingsSaving = false);
    }
  }

  void _applyAppearance(String choice) {
    context.findAncestorStateOfType<_DwpAppState>()?.setAppearance(choice);
    unawaited(SharedPreferences.getInstance()
        .then((prefs) => prefs.setString('dwp.appearance', choice)));
  }

  bool changingTheme = false;
  Future<void> _toggleAppearance() async {
    if (changingTheme) return;
    final next =
        Theme.of(context).brightness == Brightness.dark ? 'light' : 'dark';
    setState(() => changingTheme = true);
    try {
      if (token != null) {
        await _authorizedJson('/me/', 'PATCH', {
          'preferences': {'theme': next}
        });
      }
      if (!mounted) return;
      accountPreferences['theme'] = next;
      _applyAppearance(next);
    } catch (e) {
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text('Could not save appearance. $e')));
    } finally {
      if (mounted) setState(() => changingTheme = false);
    }
  }

  Future<void> _saveAccountPreferences() async {
    setState(() => accountSettingsSaving = true);
    try {
      final saved = await _authorizedJson(
          '/me/', 'PATCH', {'preferences': accountPreferences});
      if (mounted) _applyAppearance(saved['preferences']['theme'] as String);
      if (mounted)
        setState(() => accountSettings = saved as Map<String, dynamic>);
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text('Preferences saved to your account.')));
    } catch (error) {
      if (mounted)
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.toString())));
    } finally {
      if (mounted) setState(() => accountSettingsSaving = false);
    }
  }

  Future<void> _changeAccountPassword() async {
    setState(() => accountPasswordSaving = true);
    try {
      await _authorizedJson('/account/password/', 'POST', {
        'current_password': currentPasswordController.text,
        'new_password': newPasswordController.text,
        'confirm_password': confirmPasswordController.text,
      });
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text('Password changed. Sign in again on your devices.')));
      await _logout();
    } catch (error) {
      if (mounted)
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.toString())));
    } finally {
      if (mounted) setState(() => accountPasswordSaving = false);
    }
  }

  Widget _accountSettingsView() {
    if (accountSettingsLoading) {
      return const Center(child: CircularProgressIndicator());
    }
    if (accountSettings.isEmpty) {
      return Center(
          child: Padding(
              padding: const EdgeInsets.all(22),
              child: Column(mainAxisSize: MainAxisSize.min, children: [
                const Text('Account settings could not be loaded.'),
                const SizedBox(height: 10),
                OutlinedButton.icon(
                    onPressed: _loadAccountSettings,
                    icon: const Icon(Icons.refresh),
                    label: const Text('Try again'))
              ])));
    }
    final notifications = Map<String, dynamic>.from(
        accountPreferences['notifications'] as Map? ?? const {});
    Widget field(String label, TextEditingController controller,
            {TextInputType? keyboardType, bool email = false}) =>
        Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: TextField(
                controller: controller,
                keyboardType: keyboardType,
                textCapitalization:
                    email ? TextCapitalization.none : TextCapitalization.words,
                decoration: InputDecoration(
                    labelText: label,
                    border: const OutlineInputBorder(),
                    isDense: true)));
    return ListView(
        padding: const EdgeInsets.fromLTRB(14, 14, 14, 28),
        children: [
          Text('Account settings',
              style:
                  const TextStyle(fontSize: 20, fontWeight: FontWeight.w700)),
          const SizedBox(height: 4),
          Text(
              'Manage your ${employerMode ? 'employer' : 'worker'} account, privacy, and sign-in security.',
              style: TextStyle(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                  fontSize: 12)),
          const SizedBox(height: 14),
          Card(
              color: Theme.of(context).colorScheme.surface,
              child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Row(children: [
                          Icon(Icons.person_outline, color: primaryBlue),
                          SizedBox(width: 8),
                          Text('Personal information',
                              style: TextStyle(fontWeight: FontWeight.w700))
                        ]),
                        const SizedBox(height: 12),
                        field('Display name', displayNameController),
                        field('Email address', emailController,
                            keyboardType: TextInputType.emailAddress,
                            email: true),
                        Row(children: [
                          Expanded(
                              child: field('First name', firstNameController)),
                          const SizedBox(width: 9),
                          Expanded(
                              child: field('Last name', lastNameController))
                        ]),
                        field('Phone number', phoneNumberController,
                            keyboardType: TextInputType.phone),
                        TextFormField(
                            readOnly: true,
                            initialValue:
                                accountSettings['username'] as String? ?? '',
                            decoration: const InputDecoration(
                                labelText: 'Username',
                                border: OutlineInputBorder(),
                                isDense: true)),
                        const SizedBox(height: 12),
                        SizedBox(
                            width: double.infinity,
                            child: FilledButton(
                                onPressed: accountSettingsSaving
                                    ? null
                                    : _saveAccountProfile,
                                child: Text(accountSettingsSaving
                                    ? 'Saving…'
                                    : 'Save profile')))
                      ]))),
          const SizedBox(height: 10),
          Card(
              color: Theme.of(context).colorScheme.surface,
              child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Row(children: [
                          Icon(Icons.tune, color: primaryBlue),
                          SizedBox(width: 8),
                          Text('Preferences and privacy',
                              style: TextStyle(fontWeight: FontWeight.w700))
                        ]),
                        const SizedBox(height: 8),
                        DropdownButtonFormField<String>(
                            value: accountPreferences['theme'] as String? ??
                                'system',
                            decoration: const InputDecoration(
                                labelText: 'Appearance',
                                border: OutlineInputBorder(),
                                isDense: true),
                            items: const [
                              DropdownMenuItem(
                                  value: 'system',
                                  child: Text('Use device setting')),
                              DropdownMenuItem(
                                  value: 'light', child: Text('Light')),
                              DropdownMenuItem(
                                  value: 'dark', child: Text('Dark'))
                            ],
                            onChanged: (value) {
                              if (value != null)
                                setState(() => accountPreferences = {
                                      ...accountPreferences,
                                      'theme': value
                                    });
                            }),
                        const SizedBox(height: 9),
                        DropdownButtonFormField<String>(
                            value: accountPreferences['language'] as String? ??
                                'en',
                            decoration: const InputDecoration(
                                labelText: 'Language',
                                border: OutlineInputBorder(),
                                isDense: true),
                            items: const [
                              DropdownMenuItem(
                                  value: 'en', child: Text('English')),
                              DropdownMenuItem(
                                  value: 'sw', child: Text('Kiswahili'))
                            ],
                            onChanged: (value) {
                              if (value != null)
                                setState(() => accountPreferences = {
                                      ...accountPreferences,
                                      'language': value
                                    });
                            }),
                        const SizedBox(height: 9),
                        DropdownButtonFormField<String>(
                            value: accountPreferences['timezone'] as String? ??
                                'Africa/Nairobi',
                            decoration: const InputDecoration(
                                labelText: 'Time zone',
                                border: OutlineInputBorder(),
                                isDense: true),
                            items: const [
                              DropdownMenuItem(
                                  value: 'Africa/Nairobi',
                                  child: Text('East Africa Time')),
                              DropdownMenuItem(value: 'UTC', child: Text('UTC'))
                            ],
                            onChanged: (value) {
                              if (value != null)
                                setState(() => accountPreferences = {
                                      ...accountPreferences,
                                      'timezone': value
                                    });
                            }),
                        const SizedBox(height: 9),
                        DropdownButtonFormField<String>(
                            value: accountPreferences['profile_visibility']
                                    as String? ??
                                'platform',
                            decoration: const InputDecoration(
                                labelText: 'Profile visibility',
                                border: OutlineInputBorder(),
                                isDense: true),
                            items: const [
                              DropdownMenuItem(
                                  value: 'platform',
                                  child: Text('DWP members')),
                              DropdownMenuItem(
                                  value: 'public', child: Text('Public')),
                              DropdownMenuItem(
                                  value: 'private', child: Text('Private'))
                            ],
                            onChanged: (value) {
                              if (value != null)
                                setState(() => accountPreferences = {
                                      ...accountPreferences,
                                      'profile_visibility': value
                                    });
                            }),
                        SwitchListTile.adaptive(
                            contentPadding: EdgeInsets.zero,
                            title: const Text(
                                'Discoverable to matching opportunities',
                                style: TextStyle(fontSize: 12)),
                            subtitle: const Text(
                                'Allow your account to appear in relevant talent searches.',
                                style: TextStyle(fontSize: 10)),
                            value:
                                accountPreferences['discoverable'] as bool? ??
                                    true,
                            onChanged: (value) => setState(() =>
                                accountPreferences = {
                                  ...accountPreferences,
                                  'discoverable': value
                                })),
                        const Divider(),
                        const Text('Notification preferences',
                            style: TextStyle(
                                fontWeight: FontWeight.w700, fontSize: 12)),
                        const SizedBox(height: 3),
                        Text(
                            'Delivery depends on notification channels being available.',
                            style: TextStyle(
                                color: Theme.of(context)
                                    .colorScheme
                                    .onSurfaceVariant,
                                fontSize: 10)),
                        ...const {
                          'applications': 'Application updates',
                          'assignments': 'Task and project updates',
                          'messages': 'Messages',
                          'payments': 'Payment updates',
                          'product_updates': 'Product news'
                        }.entries.map((entry) => SwitchListTile.adaptive(
                            contentPadding: EdgeInsets.zero,
                            dense: true,
                            title: Text(entry.value,
                                style: const TextStyle(fontSize: 12)),
                            value: notifications[entry.key] as bool? ?? false,
                            onChanged: (value) {
                              setState(() {
                                accountPreferences = {
                                  ...accountPreferences,
                                  'notifications': {
                                    ...notifications,
                                    entry.key: value
                                  }
                                };
                              });
                            })),
                        SizedBox(
                            width: double.infinity,
                            child: FilledButton(
                                onPressed: accountSettingsSaving
                                    ? null
                                    : _saveAccountPreferences,
                                child: Text(accountSettingsSaving
                                    ? 'Saving…'
                                    : 'Save preferences')))
                      ]))),
          const SizedBox(height: 10),
          Card(
              color: Theme.of(context).colorScheme.surface,
              child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Row(children: [
                          Icon(Icons.lock_outline, color: primaryBlue),
                          SizedBox(width: 8),
                          Text('Password and sign-in',
                              style: TextStyle(fontWeight: FontWeight.w700))
                        ]),
                        const SizedBox(height: 6),
                        Text(
                            'Changing your password signs out active sessions on your devices.',
                            style: TextStyle(
                                color: Theme.of(context)
                                    .colorScheme
                                    .onSurfaceVariant,
                                fontSize: 10)),
                        const SizedBox(height: 12),
                        TextField(
                            controller: currentPasswordController,
                            obscureText: true,
                            decoration: const InputDecoration(
                                labelText: 'Current password',
                                border: OutlineInputBorder(),
                                isDense: true)),
                        const SizedBox(height: 9),
                        TextField(
                            controller: newPasswordController,
                            obscureText: true,
                            decoration: const InputDecoration(
                                labelText:
                                    'New password (at least 10 characters)',
                                border: OutlineInputBorder(),
                                isDense: true)),
                        const SizedBox(height: 9),
                        TextField(
                            controller: confirmPasswordController,
                            obscureText: true,
                            decoration: const InputDecoration(
                                labelText: 'Confirm new password',
                                border: OutlineInputBorder(),
                                isDense: true)),
                        const SizedBox(height: 12),
                        SizedBox(
                            width: double.infinity,
                            child: OutlinedButton(
                                onPressed: accountPasswordSaving
                                    ? null
                                    : _changeAccountPassword,
                                child: Text(accountPasswordSaving
                                    ? 'Updating…'
                                    : 'Change password')))
                      ]))),
          const SizedBox(height: 10),
          Card(
              color: Theme.of(context).colorScheme.surfaceContainer,
              child: ListTile(
                  leading: const Icon(Icons.verified_user_outlined,
                      color: primaryBlue),
                  title: Text(
                      '${employerMode ? 'Employer' : 'Worker'} account access',
                      style: const TextStyle(
                          fontWeight: FontWeight.w700, fontSize: 12)),
                  subtitle: const Text(
                      'Your account type is fixed. Contact platform support if you need access help.',
                      style: TextStyle(fontSize: 10))))
        ]);
  }

  Future<String?> _refreshAccessToken() async {
    if (refreshInFlight != null) return refreshInFlight;
    final generation = sessionGeneration;
    final pending = () async {
      final prefs = await SharedPreferences.getInstance();
      final refresh = prefs.getString('refresh');
      if (generation != sessionGeneration) return null;
      if (refresh == null) {
        await _logout(expired: true);
        return null;
      }
      try {
        final response = await http.post(
            Uri.parse('$apiBase/auth/token/refresh/'),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode({'refresh': refresh}));
        if (response.statusCode >= 400) {
          if (generation == sessionGeneration &&
              [400, 401, 403].contains(response.statusCode)) {
            await _logout(expired: true);
          }
          return null;
        }
        final body = jsonDecode(response.body) as Map<String, dynamic>;
        final access = body['access'] as String;
        if (generation != sessionGeneration) return null;
        if (body['refresh'] is String) {
          await prefs.setString('refresh', body['refresh'] as String);
        }
        if (generation != sessionGeneration) return null;
        await prefs.setString('access', access);
        if (generation != sessionGeneration) return null;
        token = access;
        return access;
      } catch (_) {
        return null;
      }
    }();
    refreshInFlight = pending;
    try {
      return await pending;
    } finally {
      refreshInFlight = null;
    }
  }

  List<Map<String, dynamic>> _results(dynamic value) =>
      ((value as Map<String, dynamic>)['results'] as List)
          .cast<Map<String, dynamic>>();
  int _syncVersion = 0;

  static const visibilityPath = '/assignments/visibility/';
  static const filters = <String, List<String>>{
    'All Tasks': [],
    'Active Tasks': ['active', 'revision'],
    'Pending Tasks': ['pending'],
    'Under Review': ['submitted', 'disputed'],
    'Completed Tasks': ['approved'],
    'Hidden Tasks': [],
    'Cancelled Tasks': ['cancelled', 'returned', 'rejected']
  };
  String taskFilter = 'All Tasks';
  Map<String, dynamic>? visibility;
  bool savingVisibility = false;
  Future<void> saveVisibility(Map<String, dynamic> change) async {
    final generation = sessionGeneration;
    setState(() => savingVisibility = true);
    _syncVersion++;
    try {
      final saved = await _authorizedJson(visibilityPath, 'POST', change);
      if (mounted && generation == sessionGeneration)
        setState(() => visibility = saved);
    } catch (e) {
      if (mounted)
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('$e')));
    } finally {
      if (mounted) setState(() => savingVisibility = false);
    }
  }

  Future<void> _syncWork() async {
    if (workspaceLoading || token == null) return;
    final version = ++_syncVersion;
    try {
      final data = await Future.wait([
        _authorizedGet('/assignments/'),
        _authorizedGet('/applications/'),
        _authorizedGet('/submissions/'),
        if (!employerMode) _authorizedGet(visibilityPath),
      ]);
      if (!mounted || token == null || version != _syncVersion) return;
      setState(() {
        assignments = _results(data[0]);
        applications = _results(data[1]);
        submissions = _results(data[2]);
        if (!employerMode && !savingVisibility) visibility = data[3];
      });
    } catch (_) {
      // Retain the last successful snapshot until the next refresh.
    }
  }

  Future<void> _loadWorkspace() async {
    _syncVersion++;
    if (token == null) return;
    final generation = sessionGeneration;
    setState(() {
      workspaceLoading = true;
      workspaceError = null;
    });
    try {
      navStore ??= await SharedPreferences.getInstance();
      final account = await _authorizedGet('/me/');
      if (!mounted || generation != sessionGeneration) return;
      final appearance = account['preferences']?['theme'];
      if (appearance is String && !changingTheme) {
        accountPreferences['theme'] = appearance;
        _applyAppearance(appearance);
      }
      final values = await Future.wait([
        Future.value(account),
        _authorizedGet('/applications/'),
        _authorizedGet('/assignments/'),
        _authorizedGet('/wallet/'),
        _authorizedGet('/memberships/'),
        _authorizedGet('/listings/'),
        _authorizedGet('/ledger/?scope=personal'),
        _authorizedGet('/ledger/?scope=organization'),
        _authorizedGet('/submissions/'),
        if (account['account_type'] == 'worker') _authorizedGet(visibilityPath)
      ]);
      if (!mounted || generation != sessionGeneration) return;
      final restoring = restorePending;
      setState(() {
        userId = values[0]['id'] as int?;
        employerMode = values[0]['account_type'] == 'employer';
        applications = _results(values[1]);
        assignments = _results(values[2]);
        wallets = (values[3] as List).cast<Map<String, dynamic>>();
        memberships = _results(values[4]);
        listings =
            _results(values[5]).map((item) => Listing.fromJson(item)).toList();
        ledger = [..._results(values[6]), ..._results(values[7])];
        submissions = _results(values[8]);
        if (!employerMode) visibility = values[9];
        _restoreScreen();
      });
      if (restoring &&
          ((!employerMode && tab == 5) ||
              (employerMode && tab != 0 && employerSection == 'Settings'))) {
        unawaited(_loadAccountSettings());
      }
      unawaited(_refreshNotifications());
      if (!employerMode) unawaited(_refreshWorkerPerformance());
      notificationsTimer ??= Timer.periodic(const Duration(seconds: 30), (_) {
        unawaited(_syncWork());
        unawaited(_refreshNotifications());
        if (!employerMode) unawaited(_refreshWorkerPerformance());
      });
      _startClientTelemetry();
    } catch (e) {
      if (!mounted || generation != sessionGeneration) return;
      setState(() => workspaceError = e.toString());
      unawaited(_sendClientTelemetry(
          eventType: 'error', errorType: e.runtimeType.toString()));
      if (mounted)
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.toString())));
    } finally {
      if (mounted) setState(() => workspaceLoading = false);
    }
  }

  Future<void> _refreshNotifications() async {
    if (token == null) return;
    try {
      final result = await _authorizedGet('/notifications/');
      if (!mounted || token == null) return;
      setState(() => notifications = _results(result));
    } catch (_) {
      // Notification delivery is optional and must not block either workspace.
    }
  }

  Future<void> _refreshWorkerPerformance() async {
    if (token == null || employerMode) return;
    try {
      final result = await _authorizedGet('/workers/me/performance/');
      if (mounted && result is Map<String, dynamic>) {
        setState(() => workerPerformance = result);
      }
    } catch (_) {
      // Performance data is supplemental and should not block worker access.
    }
  }

  Future<void> _markNotificationRead(int id) async {
    try {
      final saved =
          await _authorizedJson('/notifications/$id/read/', 'POST', {});
      if (!mounted) return;
      setState(() {
        notifications = notifications
            .map((item) => item['id'] == id
                ? Map<String, dynamic>.from(saved as Map)
                : item)
            .toList();
      });
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.toString())));
      }
    }
  }

  Future<void> _showNotifications() async {
    if (token == null) return;
    await _refreshNotifications();
    if (!mounted) return;
    await showModalBottomSheet<void>(
        context: context,
        isScrollControlled: true,
        showDragHandle: true,
        builder: (sheetContext) => SafeArea(
            child: SizedBox(
                height: MediaQuery.of(sheetContext).size.height * .72,
                child: Column(children: [
                  const Padding(
                      padding: EdgeInsets.fromLTRB(18, 4, 18, 12),
                      child: Align(
                          alignment: Alignment.centerLeft,
                          child: Text('Notifications',
                              style: TextStyle(
                                  fontSize: 18, fontWeight: FontWeight.w700)))),
                  Expanded(
                      child: notifications.isEmpty
                          ? const Center(child: Text('You’re all caught up.'))
                          : ListView.separated(
                              padding: const EdgeInsets.fromLTRB(12, 0, 12, 18),
                              itemCount: notifications.length,
                              separatorBuilder: (_, __) =>
                                  const SizedBox(height: 4),
                              itemBuilder: (context, index) {
                                final item = notifications[index];
                                final isRead = item['is_read'] == true;
                                final created = DateTime.tryParse(
                                    item['created_at'] as String? ?? '');
                                return Card(
                                    color: isRead
                                        ? Theme.of(context).colorScheme.surface
                                        : Theme.of(context)
                                            .colorScheme
                                            .surfaceContainer,
                                    child: ListTile(
                                        leading: Icon(
                                            item['category'] == 'payments'
                                                ? Icons.payments_outlined
                                                : item['category'] == 'messages'
                                                    ? Icons.chat_bubble_outline
                                                    : Icons.notifications_none,
                                            color: primaryBlue),
                                        title: Text(
                                            item['title'] as String? ??
                                                'DWP update',
                                            style: const TextStyle(
                                                fontWeight: FontWeight.w700,
                                                fontSize: 13)),
                                        subtitle: Text(
                                            '${item['message'] ?? ''}${created == null ? '' : '\n${DateFormat.yMMMd().add_jm().format(created.toLocal())}'}'),
                                        trailing: isRead
                                            ? const Icon(Icons.done,
                                                color: Colors.blueGrey)
                                            : const Icon(Icons.circle,
                                                size: 10, color: primaryBlue),
                                        onTap: isRead
                                            ? null
                                            : () => _markNotificationRead(
                                                item['id'] as int)));
                              }))
                ]))));
  }

  String _newClientTelemetrySessionId() {
    final random = math.Random.secure();
    final bytes = List<int>.generate(16, (_) => random.nextInt(256));
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    final hex =
        bytes.map((value) => value.toRadixString(16).padLeft(2, '0')).join();
    return '${hex.substring(0, 8)}-${hex.substring(8, 12)}-${hex.substring(12, 16)}-${hex.substring(16, 20)}-${hex.substring(20)}';
  }

  void _startClientTelemetry() {
    if (token == null || clientTelemetrySessionId != null) return;
    clientTelemetrySessionId = _newClientTelemetrySessionId();
    clientUptime = Stopwatch()..start();
    unawaited(_sendClientTelemetry());
    clientTelemetryTimer = Timer.periodic(
        const Duration(minutes: 1), (_) => unawaited(_sendClientTelemetry()));
  }

  Future<void> _sendClientTelemetry(
      {String eventType = 'heartbeat', String? errorType}) async {
    final sessionId = clientTelemetrySessionId;
    final currentToken = token;
    if (sessionId == null || currentToken == null) return;
    final safeErrorType = errorType == null
        ? null
        : RegExp(r'[A-Za-z][A-Za-z0-9_.-]{0,99}')
                .firstMatch(errorType)
                ?.group(0) ??
            'ClientError';
    final payload = <String, dynamic>{
      'session_id': sessionId,
      'platform':
          defaultTargetPlatform == TargetPlatform.iOS ? 'ios' : 'android',
      'app_version': '0.1.0+1',
      'event_type': eventType,
      'uptime_seconds': math.min(clientUptime.elapsed.inSeconds, 2678400),
      'api_latency_ms': lastClientApiLatencyMs,
      if (safeErrorType != null) 'error_type': safeErrorType,
    };
    final elapsed = Stopwatch()..start();
    try {
      var response = await http.post(Uri.parse('$apiBase/client-telemetry/'),
          headers: {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer $currentToken'
          },
          body: jsonEncode(payload));
      if (response.statusCode == 401) {
        final renewed = await _refreshAccessToken();
        if (renewed != null) {
          response = await http.post(Uri.parse('$apiBase/client-telemetry/'),
              headers: {
                'Content-Type': 'application/json',
                'Authorization': 'Bearer $renewed'
              },
              body: jsonEncode(payload));
        }
      }
      if (response.statusCode < 400) {
        lastClientApiLatencyMs = elapsed.elapsedMilliseconds;
      }
    } catch (_) {
      // Telemetry must not interrupt worker or employer tasks.
    }
  }

  Future<void> _decision(int id, String decision) async {
    try {
      await _authorizedJson(
          '/applications/$id/decision/', 'POST', {'decision': decision});
      await _loadWorkspace();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text(decision == 'accepted'
                ? 'Application accepted. The worker was notified.'
                : 'Application declined. The worker was notified.')));
      }
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.toString())));
      }
    }
  }

  Future<void> _review(int id, String decision) async {
    if (reviewSubmitting.contains(id)) return;
    final latest = submissions
        .where((item) => item['assignment'] == id)
        .fold<Map<String, dynamic>?>(
            null,
            (best, current) => best == null ||
                    (current['revision_number'] as int) >
                        (best['revision_number'] as int)
                ? current
                : best);
    if (latest == null) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('The submitted work could not be found.')));
      return;
    }
    const fixedScores = {
      'no_errors': 100,
      'minor': 75,
      'simple': 65,
      'moderate': 40,
    };
    var classification = decision == 'approve' ? 'no_errors' : 'moderate';
    var qualityScore = decision == 'approve' ? '100' : '40';
    var feedback = '';
    String? validationMessage;
    final feedbackController = TextEditingController();
    final scoreController = TextEditingController(text: qualityScore);
    final reviewInput = await showDialog<Map<String, dynamic>>(
        context: context,
        builder: (dialogContext) => StatefulBuilder(
            builder: (context, setDialogState) => AlertDialog(
                  title: Text(decision == 'approve'
                      ? 'Review and approve work'
                      : decision == 'revision'
                          ? 'Request a revision'
                          : 'Reject submitted work'),
                  content: SingleChildScrollView(
                      child: Column(mainAxisSize: MainAxisSize.min, children: [
                    DropdownButtonFormField<String>(
                        value: classification,
                        decoration: const InputDecoration(
                            labelText: 'Error classification',
                            border: OutlineInputBorder()),
                        items: const [
                          DropdownMenuItem(
                              value: 'no_errors',
                              child: Text('No errors · 100%')),
                          DropdownMenuItem(
                              value: 'human_error',
                              child: Text('Human errors · 90–99%')),
                          DropdownMenuItem(
                              value: 'minor',
                              child: Text('Minor errors · 75%')),
                          DropdownMenuItem(
                              value: 'simple',
                              child: Text('Simple errors · 65%')),
                          DropdownMenuItem(
                              value: 'moderate',
                              child: Text('Moderate errors · 40%')),
                          DropdownMenuItem(
                              value: 'major',
                              child: Text('Major errors · below 20%')),
                        ],
                        onChanged: (value) {
                          if (value == null) return;
                          setDialogState(() {
                            classification = value;
                            qualityScore = (fixedScores[value] ??
                                    (value == 'human_error' ? 95 : 19))
                                .toString();
                            scoreController.text = qualityScore;
                          });
                        }),
                    if (classification == 'human_error' ||
                        classification == 'major') ...[
                      const SizedBox(height: 10),
                      TextField(
                          controller: scoreController,
                          keyboardType: TextInputType.number,
                          decoration: InputDecoration(
                              labelText: 'Quality score (%)',
                              helperText: classification == 'human_error'
                                  ? 'Enter 90–99'
                                  : 'Enter 0–19',
                              border: const OutlineInputBorder()),
                          onChanged: (value) => qualityScore = value)
                    ],
                    const SizedBox(height: 10),
                    TextField(
                        controller: feedbackController,
                        minLines: 3,
                        maxLines: 5,
                        maxLength: 4000,
                        decoration: const InputDecoration(
                            labelText: 'Review feedback (required)',
                            border: OutlineInputBorder()),
                        onChanged: (value) => feedback = value),
                    if (validationMessage != null)
                      Align(
                          alignment: Alignment.centerLeft,
                          child: Text(validationMessage!,
                              style: const TextStyle(color: Colors.red)))
                  ])),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(dialogContext),
                        child: const Text('Cancel')),
                    FilledButton(
                        onPressed: () {
                          final parsed = int.tryParse(qualityScore);
                          final validScore = classification == 'human_error'
                              ? parsed != null && parsed >= 90 && parsed <= 99
                              : classification == 'major'
                                  ? parsed != null && parsed >= 0 && parsed < 20
                                  : parsed == fixedScores[classification];
                          if (feedback.trim().length < 3) {
                            setDialogState(() => validationMessage =
                                'Write at least 3 characters of feedback.');
                            return;
                          }
                          if (!validScore) {
                            setDialogState(() => validationMessage =
                                'Enter a score that matches this classification.');
                            return;
                          }
                          Navigator.pop(dialogContext, {
                            'classification': classification,
                            'quality_score': parsed,
                            'feedback': feedback.trim(),
                          });
                        },
                        child: Text(decision == 'approve'
                            ? 'Approve and settle'
                            : decision == 'revision'
                                ? 'Request revision'
                                : 'Reject work'))
                  ],
                )));
    feedbackController.dispose();
    scoreController.dispose();
    if (reviewInput == null) return;
    setState(() => reviewSubmitting.add(id));
    try {
      final result = await _authorizedJson('/assignments/$id/review/', 'POST', {
        'submission_id': latest['id'],
        'decision': decision,
        ...reviewInput,
        'bonus_amount_minor': 0,
      }) as Map<String, dynamic>;
      await _loadWorkspace();
      if (mounted) {
        final message = decision == 'approve'
            ? 'Quality rating saved. ${result['payout_message'] as String? ?? 'Payment status updated.'}'
            : decision == 'revision'
                ? 'Revision requested. The worker has been notified.'
                : 'Work rejected. The worker has been notified.';
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(message)));
      }
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.toString())));
      }
    } finally {
      if (mounted) setState(() => reviewSubmitting.remove(id));
    }
  }

  Future<void> _returnedWorkAction(
      int caseId, String action, List<Map<String, dynamic>> applicants) async {
    final messageController = TextEditingController();
    int? applicationId;
    String? validationMessage;
    final result = await showDialog<Map<String, dynamic>>(
        context: context,
        builder: (dialogContext) => StatefulBuilder(
            builder: (context, setDialogState) => AlertDialog(
                  title: Text({
                    'message': 'Message worker',
                    'offer_back': 'Offer work back to worker',
                    'resolve': 'Resolve returned work',
                    'reassign': 'Reassign returned work',
                    'escalate': 'Escalate return case',
                  }[action]!),
                  content: SingleChildScrollView(
                      child: Column(mainAxisSize: MainAxisSize.min, children: [
                    if (action == 'reassign') ...[
                      if (applicants.isEmpty)
                        const Align(
                            alignment: Alignment.centerLeft,
                            child: Text(
                                'No other pending applicants are available for this listing.'))
                      else
                        DropdownButtonFormField<int>(
                            initialValue: applicationId,
                            decoration: const InputDecoration(
                                labelText: 'Pending applicant',
                                border: OutlineInputBorder()),
                            items: applicants
                                .map((app) => DropdownMenuItem<int>(
                                    value: app['id'] as int,
                                    child: Text(
                                        'Worker #${app['worker']} · application #${app['id']}')))
                                .toList(),
                            onChanged: (value) =>
                                setDialogState(() => applicationId = value)),
                      const SizedBox(height: 10),
                    ],
                    TextField(
                        controller: messageController,
                        minLines: 3,
                        maxLines: 5,
                        maxLength: 4000,
                        decoration: const InputDecoration(
                            labelText: 'Message or resolution note',
                            border: OutlineInputBorder())),
                    if (validationMessage != null)
                      Align(
                          alignment: Alignment.centerLeft,
                          child: Text(validationMessage!,
                              style: const TextStyle(color: Colors.red)))
                  ])),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(dialogContext),
                        child: const Text('Cancel')),
                    FilledButton(
                        onPressed: () {
                          if (messageController.text.trim().length < 3) {
                            setDialogState(() => validationMessage =
                                'Enter a note with at least 3 characters.');
                            return;
                          }
                          if (action == 'reassign' && applicationId == null) {
                            setDialogState(() => validationMessage =
                                'Select a pending applicant to reassign the work.');
                            return;
                          }
                          Navigator.pop(dialogContext, {
                            'action': action,
                            'message': messageController.text.trim(),
                            if (action == 'reassign')
                              'application_id': applicationId,
                          });
                        },
                        child: Text(action == 'offer_back'
                            ? 'Offer assignment'
                            : action == 'reassign'
                                ? 'Reassign'
                                : 'Save'))
                  ],
                )));
    messageController.dispose();
    if (result == null) return;
    try {
      final response = await _authorizedJson(
              '/returned-work/$caseId/action/', 'POST', result)
          as Map<String, dynamic>;
      await _loadWorkspace();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text(response['detail'] as String? ??
                'Returned work updated. The worker has been notified.')));
      }
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.toString())));
      }
    }
  }

  Future<void> _submitWork(int id, String savedPayoutPhone) async {
    final assignment = assignments.firstWhere((item) => item['id'] == id,
        orElse: () => <String, dynamic>{});
    final isMockPayment = assignment['payment_mode'] == 'mock';
    final result = await showDialog<Map<String, String>>(
        context: context,
        builder: (dialogContext) {
          final message = TextEditingController();
          final deliverable = TextEditingController();
          final payoutPhone = TextEditingController(text: savedPayoutPhone);
          return AlertDialog(
              title: const Text('Submit completed work'),
              content: SingleChildScrollView(
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                TextField(
                    controller: message,
                    minLines: 3,
                    maxLines: 5,
                    decoration: const InputDecoration(
                        labelText: 'Work summary',
                        hintText: 'Describe what you completed.')),
                const SizedBox(height: 10),
                TextField(
                    controller: deliverable,
                    keyboardType: TextInputType.url,
                    decoration: const InputDecoration(
                        labelText: 'Deliverable link (optional)')),
                const SizedBox(height: 10),
                if (!isMockPayment)
                  TextField(
                      controller: payoutPhone,
                      keyboardType: TextInputType.phone,
                      decoration: const InputDecoration(
                          labelText: 'M-Pesa payout number',
                          hintText: '0712345678 or +254712345678',
                          helperText:
                              'Required for live M-Pesa payout after approval.'))
              ])),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(dialogContext),
                    child: const Text('Cancel')),
                FilledButton(
                    onPressed: () => Navigator.pop(dialogContext, {
                          'message': message.text.trim(),
                          'deliverable_url': deliverable.text.trim(),
                          'payout_phone': payoutPhone.text.trim()
                        }),
                    child: const Text('Submit'))
              ]);
        });
    if (result == null || (result['message'] ?? '').isEmpty) return;
    if (!isMockPayment && (result['payout_phone'] ?? '').isEmpty) {
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text(
                'Add your M-Pesa number when submitting work so payment can be sent after approval.')));
      return;
    }
    final response = await http.post(Uri.parse('$apiBase/submissions/'),
        headers: {
          'Content-Type': 'application/json',
          'Authorization': 'Bearer $token'
        },
        body: jsonEncode({'assignment': id, ...result}));
    if (response.statusCode >= 400) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text('Could not submit work: ${response.body}')));
      }
      return;
    }
    await _loadWorkspace();
  }

  Widget _localWorkAction() => Padding(
        padding: const EdgeInsets.symmetric(vertical: 10),
        child: FilledButton.icon(
          icon: const Icon(Icons.add_location_alt_outlined),
          label: const Text('Post hyperlocal work'),
          onPressed: () => _createWork(initialMode: 'onsite'),
        ),
      );

  Future<void> _createWork({String initialMode = 'remote'}) async {
    if (!employerMode || token == null) return;
    try {
      await _showWorkForm(initialMode);
    } catch (e) {
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text('Could not complete the post. $e')));
    }
  }

  Future<void> _showWorkForm(String initialMode) async {
    var orgs = memberships
        .where((m) =>
            m['is_active'] == true && ['owner', 'manager'].contains(m['role']))
        .toList();
    if (orgs.isEmpty) {
      final name = TextEditingController();
      final organizationName = await showDialog<String>(
          context: context,
          builder: (context) => AlertDialog(
                  title: const Text('Set up employer workspace'),
                  content: TextField(
                      controller: name,
                      decoration: const InputDecoration(
                          labelText: 'Organization name')),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(context),
                        child: const Text('Cancel')),
                    FilledButton(
                        onPressed: () =>
                            Navigator.pop(context, name.text.trim()),
                        child: const Text('Continue'))
                  ]));
      if (organizationName == null || organizationName.isEmpty || !mounted)
        return;
      final slug = organizationName
              .toLowerCase()
              .replaceAll(RegExp(r'[^a-z0-9]+'), '-')
              .replaceAll(RegExp(r'^-+|-+$'), '') +
          '-${DateTime.now().millisecondsSinceEpoch.toString().substring(8)}';
      final created = await http.post(Uri.parse('$apiBase/organizations/'),
          headers: {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer $token'
          },
          body: jsonEncode(
              {'name': organizationName, 'slug': slug, 'country_code': 'KE'}));
      if (created.statusCode >= 400) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text('Could not create the organization.')));
        return;
      }
      final org = jsonDecode(created.body) as Map<String, dynamic>;
      final membership = <String, dynamic>{
        'organization': org['id'],
        'organization_name': org['name'],
        'role': 'owner',
        'is_active': true
      };
      setState(() {
        memberships = [...memberships, membership];
      });
      orgs = [membership];
    }
    final cats = await _authorizedGet('/categories/');
    final categories = (cats as Map<String, dynamic>)['results'] as List;
    if (!mounted) return;
    if (categories.isEmpty)
      throw Exception('No work categories are available.');
    final title = TextEditingController();
    final description = TextEditingController();
    final pay = TextEditingController();
    var workMode = initialMode;
    bool findingSite = false;
    String? siteError;
    Map<String, dynamic> point = {};
    bool hourly = false;
    final hours = TextEditingController(text: '1');
    final payerPhone = TextEditingController();
    final deviceModes = <String, String>{};
    List<String> devicesInGroup(String group) => deviceModes.entries
        .where((entry) => entry.value == group)
        .map((entry) => entry.key)
        .toList();
    bool invalidAlternativeGroup() =>
        ['alternative_1', 'alternative_2', 'alternative_3'].any((group) {
          final count = devicesInGroup(group).length;
          return count == 1;
        });
    Map<String, dynamic> buildDeviceRequirements() => {
          'mandatory': deviceModes.entries
              .where((entry) => entry.value == 'mandatory')
              .map((entry) => entry.key)
              .toList(),
          'alternatives': ['alternative_1', 'alternative_2', 'alternative_3']
              .map(devicesInGroup)
              .where((group) => group.length >= 2)
              .toList(),
          'optional': deviceModes.entries
              .where((entry) => entry.value == 'optional')
              .map((entry) => entry.key)
              .toList(),
        };
    int organization = orgs.first['organization'] as int;
    int category = categories.first['id'] as int;
    final values = await showDialog<List<dynamic>>(
        context: context,
        builder: (context) => StatefulBuilder(
            builder: (context, setDialog) => AlertDialog(
                    title: Column(mainAxisSize: MainAxisSize.min, children: [
                      Text(workMode == 'onsite'
                          ? 'Post hyperlocal work'
                          : 'Post work'),
                      if (findingSite) const LinearProgressIndicator(),
                      if (siteError != null)
                        Text(siteError!,
                            style: const TextStyle(
                                color: Colors.red, fontSize: 13)),
                    ]),
                    content: SingleChildScrollView(
                        child:
                            Column(mainAxisSize: MainAxisSize.min, children: [
                      DropdownButtonFormField<String>(
                        initialValue: workMode,
                        isExpanded: true,
                        decoration:
                            const InputDecoration(labelText: 'Work mode'),
                        items: const [
                          DropdownMenuItem(
                              value: 'onsite',
                              child: Text('Hyperlocal (on-site)')),
                          DropdownMenuItem(
                              value: 'hybrid', child: Text('Hybrid')),
                          DropdownMenuItem(
                              value: 'remote', child: Text('Remote')),
                        ],
                        onChanged: findingSite
                            ? null
                            : (mode) {
                                if (mode == null) return;
                                setDialog(() {
                                  workMode = mode;
                                  point = {};
                                  siteError = null;
                                });
                              },
                      ),
                      Padding(
                          padding: const EdgeInsets.only(top: 8, bottom: 12),
                          child: Text(
                              workMode == 'onsite'
                                  ? 'Confirm the worksite before posting. Workers within 500 m can apply after funding and approval.'
                                  : workMode == 'hybrid'
                                      ? 'Combine remote and in-person work. Use the web workspace for digital tasks.'
                                      : 'Workers complete digital tasks on the web.',
                              style: const TextStyle(fontSize: 13))),
                      TextField(
                          controller: title,
                          decoration:
                              const InputDecoration(labelText: 'Work title')),
                      TextField(
                          controller: description,
                          maxLines: 3,
                          decoration:
                              const InputDecoration(labelText: 'Description')),
                      TextField(
                          controller: pay,
                          keyboardType: TextInputType.number,
                          decoration: InputDecoration(
                              labelText: workMode == 'onsite' && hourly
                                  ? 'Hourly rate (KES)'
                                  : 'Pay (KES)')),
                      if (workMode == 'onsite')
                        SwitchListTile(
                            title: const Text('Pay by attendance'),
                            value: hourly,
                            onChanged: (v) => setDialog(() => hourly = v)),
                      if (workMode == 'onsite' && hourly)
                        TextField(
                            controller: hours,
                            keyboardType: TextInputType.number,
                            decoration: const InputDecoration(
                                labelText: 'Maximum payable hours')),
                      if (paymentMode == 'mock')
                        const Padding(
                            padding: EdgeInsets.symmetric(vertical: 8),
                            child: Text(
                                'Mock escrow records the full budget. No payment is sent; DWP admin review comes next.'))
                      else
                        TextField(
                            controller: payerPhone,
                            keyboardType: TextInputType.phone,
                            decoration: InputDecoration(
                                labelText: 'Employer M-Pesa number',
                                hintText: '0712345678',
                                helperText: paymentMode == 'daraja'
                                    ? 'Required for live Daraja funding.'
                                    : 'Payment setup is loading; a number may be required.')),
                      DropdownButtonFormField<int>(
                          value: organization,
                          decoration:
                              const InputDecoration(labelText: 'Organization'),
                          items: orgs
                              .map((o) => DropdownMenuItem(
                                  value: o['organization'] as int,
                                  child:
                                      Text(o['organization_name'] as String)))
                              .toList(),
                          onChanged: (v) => setDialog(() => organization = v!)),
                      DropdownButtonFormField<int>(
                          value: category,
                          decoration:
                              const InputDecoration(labelText: 'Category'),
                          items: categories
                              .map((c) => DropdownMenuItem(
                                  value: c['id'] as int,
                                  child: Text(c['name'] as String)))
                              .toList(),
                          onChanged: (v) => setDialog(() => category = v!)),
                      const SizedBox(height: 10),
                      ExpansionTile(
                          tilePadding: EdgeInsets.zero,
                          title: const Text('Worker device requirements'),
                          subtitle: const Text(
                              'Set required, alternative, and optional equipment.'),
                          initiallyExpanded: false,
                          children: [
                            ...dwpDeviceOptions.map((device) => ListTile(
                                dense: true,
                                contentPadding: EdgeInsets.zero,
                                title: Text(device['label']!),
                                trailing: SizedBox(
                                    width: 190,
                                    child: DropdownButtonFormField<String>(
                                        value:
                                            deviceModes[device['id']] ?? 'none',
                                        isExpanded: true,
                                        decoration: const InputDecoration(
                                            isDense: true,
                                            border: OutlineInputBorder()),
                                        items: const [
                                          DropdownMenuItem(
                                              value: 'none',
                                              child: Text('Not required')),
                                          DropdownMenuItem(
                                              value: 'mandatory',
                                              child: Text('Mandatory')),
                                          DropdownMenuItem(
                                              value: 'alternative_1',
                                              child:
                                                  Text('Alternative group 1')),
                                          DropdownMenuItem(
                                              value: 'alternative_2',
                                              child:
                                                  Text('Alternative group 2')),
                                          DropdownMenuItem(
                                              value: 'alternative_3',
                                              child:
                                                  Text('Alternative group 3')),
                                          DropdownMenuItem(
                                              value: 'optional',
                                              child: Text('Optional')),
                                        ],
                                        onChanged: (value) => setDialog(() {
                                              if (value == null ||
                                                  value == 'none') {
                                                deviceModes
                                                    .remove(device['id']);
                                              } else {
                                                deviceModes[device['id']!] =
                                                    value;
                                              }
                                            }))))),
                            if (invalidAlternativeGroup())
                              const Padding(
                                  padding: EdgeInsets.only(bottom: 8),
                                  child: Text(
                                      'Each alternative group must contain at least two devices.',
                                      style: TextStyle(
                                          color: Colors.red, fontSize: 12)))
                          ])
                    ])),
                    actions: [
                      TextButton(
                          onPressed: () => Navigator.pop(context),
                          child: const Text('Cancel')),
                      FilledButton(
                          onPressed: invalidAlternativeGroup() || findingSite
                              ? null
                              : () async {
                                  if (title.text.trim().isEmpty ||
                                      description.text.trim().isEmpty ||
                                      (double.tryParse(pay.text) ?? 0) <= 0 ||
                                      (workMode == 'onsite' &&
                                          hourly &&
                                          (double.tryParse(hours.text) ?? 0) <=
                                              0)) {
                                    setDialog(() => siteError =
                                        'Enter a title, description, positive pay and valid hours.');
                                    return;
                                  }
                                  if (workMode == 'onsite') {
                                    setDialog(() {
                                      findingSite = true;
                                      siteError = null;
                                    });
                                    try {
                                      final confirmed = await Navigator.of(
                                              context)
                                          .push<Map<String, dynamic>>(
                                              MaterialPageRoute(
                                                  builder: (_) => SitePicker(
                                                      _location,
                                                      _authorizedJson)));
                                      if (confirmed == null) {
                                        if (context.mounted)
                                          setDialog(() => findingSite = false);
                                        return;
                                      }
                                      point = confirmed;
                                    } catch (e) {
                                      if (context.mounted)
                                        setDialog(() {
                                          findingSite = false;
                                          siteError = e.toString();
                                        });
                                      return;
                                    }
                                  }
                                  if (context.mounted)
                                    Navigator.pop(context, [
                                      title.text,
                                      description.text,
                                      pay.text,
                                      organization,
                                      category,
                                      payerPhone.text.trim(),
                                      buildDeviceRequirements()
                                    ]);
                                },
                          child: Text(paymentMode == 'mock'
                              ? 'Create and reserve mock budget'
                              : 'Create work'))
                    ])));
    if (values == null || values[0].toString().trim().isEmpty || !mounted)
      return;
    late final Map<String, dynamic> createdListing;
    try {
      createdListing = await _authorizedJson('/listings/', 'POST', {
        'organization': values[3],
        'category': values[4],
        'title': values[0],
        'description': values[1],
        'requirements': '',
        'device_requirements': values[6],
        'compensation_minor':
            ((double.tryParse(values[2].toString()) ?? 0) * 100).round(),
        'currency': 'KES',
        'access_mode': workMode == 'onsite' ? 'application' : 'hybrid',
        'work_mode': workMode,
        ...point,
        if (workMode == 'onsite') 'site_confirmed': true,
        if (workMode == 'onsite' && hourly) ...{
          'payment_model': 'hourly',
          'hourly_rate_minor':
              ((double.tryParse(values[2].toString()) ?? 0) * 100).round(),
          'estimated_duration_hours': hours.text,
          'max_payable_hours': hours.text,
        },
        'location': point['location'] ?? '',
        'status': 'draft'
      }) as Map<String, dynamic>;
    } catch (e) {
      if (mounted)
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('Could not post work. $e')));
      return;
    }
    if (!mounted) return;
    final funded = await http.post(
        Uri.parse('$apiBase/listings/${createdListing['id']}/fund/'),
        headers: {
          'Content-Type': 'application/json',
          'Authorization': 'Bearer $token'
        },
        body: jsonEncode(
            {'phone_number': paymentMode == 'daraja' ? values[5] : ''}));
    if (funded.statusCode >= 400) {
      final error = jsonDecode(funded.body) as Map<String, dynamic>;
      _navigate(() {
        tab = 1;
        employerSection = 'Projects';
      });
      await _loadWorkspace();
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text(error['detail'] as String? ??
              'Work was saved, but M-Pesa funding could not start.')));
      return;
    }
    _navigate(() {
      tab = 1;
      employerSection = 'Projects';
    });
    final funding = jsonDecode(funded.body) as Map<String, dynamic>;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text(funding['detail'] as String? ??
            (paymentMode == 'mock'
                ? 'Mock funding recorded. No money moved.'
                : 'M-Pesa prompt sent. Admin review follows successful funding.'))));
    await _loadWorkspace();
  }

  Future<void> _fundWork(int listingId) async {
    final controller = TextEditingController();
    final phone = await showDialog<String>(
        context: context,
        builder: (dialogContext) => AlertDialog(
                title: const Text('Fund work'),
                content: paymentMode == 'mock'
                    ? const Text(
                        'Record the full budget as mock escrow. No payment is sent.')
                    : TextField(
                        controller: controller,
                        keyboardType: TextInputType.phone,
                        decoration: const InputDecoration(
                            labelText: 'Employer M-Pesa number',
                            hintText: '0712345678',
                            helperText: 'Required for live Daraja funding.')),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(dialogContext),
                      child: const Text('Cancel')),
                  FilledButton(
                      onPressed: () =>
                          Navigator.pop(dialogContext, controller.text.trim()),
                      child: Text(paymentMode == 'mock'
                          ? 'Record mock escrow'
                          : 'Continue'))
                ]));
    if (phone == null || !mounted) return;
    try {
      final response = await http.post(
          Uri.parse('$apiBase/listings/$listingId/fund/'),
          headers: {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer $token'
          },
          body: jsonEncode(
              {'phone_number': paymentMode == 'daraja' ? phone : ''}));
      final result = jsonDecode(response.body) as Map<String, dynamic>;
      if (response.statusCode >= 400) {
        throw Exception(result['detail'] as String? ??
            (paymentMode == 'mock'
                ? 'Could not record mock escrow.'
                : 'Could not start M-Pesa funding.'));
      }
      await _loadWorkspace();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text(result['detail'] as String? ??
                (paymentMode == 'mock'
                    ? 'Mock funding recorded. No money moved.'
                    : 'M-Pesa prompt sent. Admin review follows successful funding.'))));
      }
    } catch (e) {
      if (mounted)
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.toString())));
    }
  }

  Widget _workspaceView() {
    if (token == null)
      return Center(
          child: Padding(
              padding: const EdgeInsets.all(28),
              child: Column(mainAxisSize: MainAxisSize.min, children: [
                const Icon(Icons.lock_outline, size: 36, color: primaryBlue),
                const SizedBox(height: 12),
                const Text('Sign in to see your work and earnings.'),
                const SizedBox(height: 12),
                FilledButton(onPressed: _login, child: const Text('Sign in'))
              ])));
    if ((!employerMode && tab == 5) ||
        (employerMode && employerSection == 'Settings')) {
      return _accountSettingsView();
    }
    if (workspaceLoading)
      return const Center(child: CircularProgressIndicator());
    if (workspaceError != null) {
      return Center(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
        Text(workspaceError!, textAlign: TextAlign.center),
        FilledButton(
            onPressed: _loadWorkspace, child: const Text('Retry workspace')),
      ]));
    }
    final canManage = memberships.any((m) =>
        m['is_active'] == true && ['owner', 'manager'].contains(m['role']));
    final ownAssignments =
        assignments.where((a) => a['worker'] == userId).toList();
    final visibleTasks = ownAssignments.where((job) {
      final hidden = job['status'] == 'approved' &&
          (visibility?['hidden'] as List? ?? []).contains(job['id']);
      if (taskFilter == 'Hidden Tasks') return hidden;
      if (hidden) return false;
      if (taskFilter == 'Pending Tasks')
        return job['status'] == 'active' && job['consent_status'] == 'pending';
      return taskFilter == 'All Tasks' ||
          filters[taskFilter]!.contains(job['status']);
    }).toList();
    final ownApplications =
        applications.where((a) => a['worker'] == userId).toList();
    final qualityRating = workerPerformance?['quality_rating'];
    final accuracyLabel = qualityRating is num
        ? '${qualityRating.toStringAsFixed(qualityRating % 1 == 0 ? 0 : 2)}%'
        : 'Not rated';
    final reviewedTasks =
        (workerPerformance?['reviewed_tasks'] as num?)?.toInt() ?? 0;
    final revisionCount =
        (workerPerformance?['revision_count'] as num?)?.toInt() ?? 0;
    final rejectionCount =
        (workerPerformance?['rejection_count'] as num?)?.toInt() ?? 0;
    Listing? findListing(dynamic id) {
      for (final item in listings) {
        if (item.id == id) return item;
      }
      return null;
    }

    final managerNames = memberships
        .where((m) =>
            m['is_active'] == true && ['owner', 'manager'].contains(m['role']))
        .map((m) => m['organization_name'] as String)
        .toSet();
    final managedListings =
        listings.where((l) => managerNames.contains(l.company)).toList();
    final pending = applications
        .where((a) =>
            a['worker'] != userId &&
            a['status'] == 'pending' &&
            managerNames.contains(findListing(a['listing'])?.company))
        .toList();
    final employerApps = applications
        .where((a) =>
            a['worker'] != userId &&
            managerNames.contains(findListing(a['listing'])?.company))
        .toList();
    final employerAssignments = assignments
        .where((a) =>
            a['worker'] != userId &&
            managerNames.contains(findListing(a['listing'])?.company))
        .toList();
    final submitted =
        employerAssignments.where((a) => a['status'] == 'submitted').toList();
    final returnedAssignments = employerAssignments
        .where((a) => a['status'] == 'returned' && a['return_case'] is Map)
        .toList();
    final orgIds = memberships
        .where((m) =>
            m['is_active'] == true && ['owner', 'manager'].contains(m['role']))
        .map((m) => m['organization'] as int)
        .toSet();
    final orgWallets = wallets
        .where((w) =>
            w['organization'] != null && orgIds.contains(w['organization']))
        .toList();
    final orgLedger = ledger
        .where((e) =>
            e['organization_id'] != null &&
            orgIds.contains(e['organization_id']))
        .toList();
    final isMockFinance = orgLedger.any((entry) => entry['is_mock'] == true);
    final personalWallets =
        wallets.where((w) => w['organization'] == null).toList();
    final isMockLedger = ledger.any((entry) => entry['is_mock'] == true);
    final balance = personalWallets.isEmpty
        ? 'No wallet yet'
        : personalWallets
            .map((w) => NumberFormat.currency(
                    locale: 'en_KE',
                    name: w['currency'] as String,
                    decimalDigits: 2)
                .format((w['balance_minor'] as int) / 100))
            .join('  ·  ');
    final openListings = listings.where((l) => l.status == 'open').toList();
    final isWorkerOverview = tab == 1 && !employerMode;
    final pageTitle = employerMode
        ? 'Employer dashboard'
        : tab == 2
            ? 'My tasks'
            : tab == 3
                ? 'Applications'
                : tab == 4
                    ? 'Earnings'
                    : 'Worker dashboard';
    return RefreshIndicator(
        onRefresh: _loadWorkspace,
        child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 17, 16, 24),
            children: [
              Row(children: [
                Expanded(
                    child: Text(pageTitle,
                        style: const TextStyle(
                            fontSize: 18, fontWeight: FontWeight.w700))),
                IconButton(
                    tooltip: 'Notifications',
                    onPressed: _showNotifications,
                    icon: Badge(
                        isLabelVisible: notifications
                            .any((item) => item['is_read'] != true),
                        child: const Icon(Icons.notifications_none,
                            color: Color(0xFF64748B)))),
                IconButton(
                    onPressed: () {
                      _navigate(() {
                        if (employerMode) {
                          employerSection = 'Settings';
                        } else {
                          tab = 5;
                        }
                      });
                      _loadAccountSettings();
                    },
                    icon: const Icon(Icons.account_circle_outlined,
                        color: primaryBlue))
              ]),
              if (isWorkerOverview) ...[
                Card(
                    color: primaryBlue,
                    child: Padding(
                        padding: const EdgeInsets.all(16),
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text('Welcome back!',
                                  style: TextStyle(
                                      color: Colors.white,
                                      fontSize: 17,
                                      fontWeight: FontWeight.w700)),
                              const SizedBox(height: 4),
                              const Text('Discover your next opportunity.',
                                  style: TextStyle(
                                      color: Color(0xFFDBEAFE), fontSize: 11))
                            ]))),
                Row(children: [
                  Expanded(
                      child: _metric(
                          isMockLedger ? 'Simulated earnings' : 'Earnings',
                          balance)),
                  const SizedBox(width: 6),
                  Expanded(
                      child: _metric(
                          'Active tasks',
                          '${ownAssignments.where((a) => [
                                'active',
                                'revision'
                              ].contains(a['status'])).length}')),
                  const SizedBox(width: 6),
                  Expanded(child: _metric('Accuracy', accuracyLabel))
                ]),
                Card(
                    color: Theme.of(context).colorScheme.surface,
                    child: ListTile(
                        leading: const Icon(Icons.verified_outlined,
                            color: primaryBlue),
                        title: const Text('Worker quality rating'),
                        subtitle: Text(
                            '$reviewedTasks finalized reviews · $revisionCount revisions · $rejectionCount rejections'),
                        trailing: Text(accuracyLabel,
                            style: TextStyle(
                                color: Theme.of(context).colorScheme.primary,
                                fontWeight: FontWeight.w800)))),
                _sectionTitle('Recommended opportunities'),
                _nearbyButton(),
                if (openListings.isEmpty)
                  _emptyCard('No opportunities yet',
                      'New opportunities will show here when employers publish work.')
                else
                  ...openListings.map((item) => Card(
                      color: Theme.of(context).colorScheme.surface,
                      child: ListTile(
                          contentPadding: const EdgeInsets.symmetric(
                              horizontal: 11, vertical: 1),
                          leading: const CircleAvatar(
                              backgroundColor: Color(0xFFDBEAFE),
                              child: Icon(Icons.work_outline,
                                  color: primaryBlue, size: 18)),
                          title: Text(item.title,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                  fontSize: 12, fontWeight: FontWeight.w600)),
                          subtitle:
                              Text(_deviceRequirementSummary(item).isEmpty ? item.company : '${item.company}\n${_deviceRequirementSummary(item)}',
                                  maxLines: 2,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(fontSize: 11)),
                          trailing: Text(item.pay,
                              style: TextStyle(
                                  fontSize: 11,
                                  color: Theme.of(context).colorScheme.primary,
                                  fontWeight: FontWeight.w600)),
                          onTap: () => _apply(item)))),
                _sectionTitle('Earnings overview'),
                _earningsChart(),
              ] else if (tab == 2 && !employerMode) ...[
                _sectionTitle('Active and recent tasks'),
                DropdownButton<String>(
                    value: taskFilter,
                    isExpanded: true,
                    items: [
                      for (final f in filters.keys)
                        DropdownMenuItem(value: f, child: Text(f))
                    ],
                    onChanged: (f) {
                      if (f != null) _navigate(() => taskFilter = f);
                    }),
                SwitchListTile(
                    title: const Text('Hide Completed Tasks'),
                    value: visibility?['hide_completed'] == true,
                    onChanged: savingVisibility
                        ? null
                        : (v) => saveVisibility({'hide_completed': v})),
                if (visibleTasks.isEmpty)
                  _emptyCard('Your assigned work will appear here.',
                      'Explore opportunities and apply to work that matches your skills.')
                else
                  ...visibleTasks.map((a) {
                    final item = findListing(a['listing']);
                    final jobSubmissions = submissions
                        .where(
                            (submission) => submission['assignment'] == a['id'])
                        .toList()
                      ..sort((x, y) => (y['revision_number'] as int)
                          .compareTo(x['revision_number'] as int));
                    final latest =
                        jobSubmissions.isEmpty ? null : jobSubmissions.first;
                    final paymentStatus = a['payment_status'] == 'pending'
                        ? 'M-Pesa payout processing'
                        : a['payment_status'] == 'failed'
                            ? 'Payout failed; reconciliation required'
                            : a['payment_status'] == 'paid'
                                ? 'Paid · ${a['payment_reference'] ?? ''}'
                                : 'Not due';
                    return Card(
                        color: Theme.of(context).colorScheme.surface,
                        child: Padding(
                            padding: const EdgeInsets.all(12),
                            child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(item?.title ?? 'Assignment #${a['id']}'),
                                  conversation(a),
                                  if (a['status'] == 'approved') ...[
                                    ExpansionTile(
                                        title: const Text('View Task Details'),
                                        children: [
                                          Text(a['terms_snapshot']
                                                  ?['description'] ??
                                              item?.description ??
                                              '')
                                        ]),
                                    if (a['payment_status'] != 'not_due')
                                      ExpansionTile(
                                          title: const Text(
                                              'View Payment Details'),
                                          children: [
                                            Text(
                                                '$paymentStatus / ${a["terms_snapshot"]?["currency"] ?? "KES"} ${((a["worker_amount_minor"] ?? 0) / 100).toStringAsFixed(2)}')
                                          ]),
                                    TextButton(
                                        onPressed: savingVisibility
                                            ? null
                                            : () => saveVisibility({
                                                  'assignment': a['id'],
                                                  'hidden': taskFilter !=
                                                      'Hidden Tasks'
                                                }),
                                        child: Text(taskFilter == 'Hidden Tasks'
                                            ? 'Restore Task'
                                            : 'Hide Completed Task'))
                                  ],
                                  Text(
                                      '${item?.company ?? 'Organization'} · ${a['status']}'),
                                  const SizedBox(height: 5),
                                  if ((item?.description ?? '').isNotEmpty) ...[
                                    const SizedBox(height: 8),
                                    Text(item!.description,
                                        style: TextStyle(
                                            color: Theme.of(context)
                                                .colorScheme
                                                .onSurface,
                                            fontSize: 13)),
                                  ],
                                  if ((item?.requirements ?? '')
                                      .isNotEmpty) ...[
                                    const SizedBox(height: 8),
                                    Text('Requirements: ${item!.requirements}',
                                        style: TextStyle(
                                            color: Theme.of(context)
                                                .colorScheme
                                                .onSurface,
                                            fontSize: 12)),
                                  ],
                                  Text('Payment: $paymentStatus'),
                                  if (latest != null) ...[
                                    const SizedBox(height: 6),
                                    Text(
                                        'Latest submission: ${latest['message']}'),
                                    if ((latest['deliverable_url'] as String?)
                                            ?.isNotEmpty ==
                                        true)
                                      Text(latest['deliverable_url'] as String)
                                  ],
                                  if (a['work_mode'] == 'onsite')
                                    _attendanceLog(a),
                                  if (a['work_mode'] == 'onsite' &&
                                      ['active', 'revision']
                                          .contains(a['status']) &&
                                      a['terms_snapshot']?['latitude'] != null)
                                    Directions(a, _location, _authorizedJson,
                                        _loadWorkspace,
                                        key: ValueKey(a['id'])),
                                  if (latest?['review'] != null)
                                    Text(
                                        '${latest!["review"]["quality_score"]}% / ${latest["review"]["feedback"]}'),
                                  if (['active', 'revision']
                                          .contains(a['status']) &&
                                      a['work_mode'] != 'onsite')
                                    const Text(
                                        'Open the DWP web workspace for digital tasks.'),
                                  if (['active', 'revision']
                                          .contains(a['status']) &&
                                      a['work_mode'] == 'onsite')
                                    Builder(builder: (_) {
                                      final active = (a['attendance'] as List)
                                          .where((s) => s['ended_at'] == null);
                                      return FilledButton(
                                          onPressed: () => _attendance(
                                              a['id'],
                                              active.isEmpty
                                                  ? null
                                                  : active.first['id']),
                                          child: Text(active.isEmpty
                                              ? 'Accept terms and check in'
                                              : 'Check out'));
                                    }),
                                  if (['active', 'revision']
                                          .contains(a['status']) &&
                                      a['work_mode'] == 'onsite' &&
                                      a['active_time_seconds'] > 0 &&
                                      (a['attendance'] as List)
                                          .every((s) => s['ended_at'] != null))
                                    Align(
                                        alignment: Alignment.centerRight,
                                        child: TextButton.icon(
                                            onPressed: () => _submitWork(
                                                a['id'] as int,
                                                a['payout_phone'] as String? ??
                                                    ''),
                                            icon: const Icon(Icons.upload_file),
                                            label: Text(
                                                a['status'] == 'revision'
                                                    ? 'Resubmit work'
                                                    : 'Submit completed work')))
                                ])));
                  }),
              ] else if (tab == 3 && !employerMode) ...[
                _sectionTitle('Applications'),
                if (ownApplications.isEmpty)
                  _emptyCard('No applications yet',
                      'Your submitted applications and their status will appear here.')
                else
                  ...ownApplications.map((a) {
                    final item = findListing(a['listing']);
                    final task = ownAssignments.firstWhere(
                        (assignment) => assignment['listing'] == a['listing'],
                        orElse: () => <String, dynamic>{});
                    return Card(
                        color: Theme.of(context).colorScheme.surface,
                        child: Padding(
                            padding: const EdgeInsets.symmetric(
                                horizontal: 12, vertical: 7),
                            child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  ListTile(
                                      contentPadding: EdgeInsets.zero,
                                      title: Text(item?.title ??
                                          'Opportunity #${a['listing']}'),
                                      subtitle: Text(
                                          '${item?.company ?? 'Organization'} · ${a['status']}'),
                                      trailing: Text(a['status'] as String)),
                                  if (a['status'] == 'accepted' &&
                                      task.isNotEmpty)
                                    Align(
                                        alignment: Alignment.centerRight,
                                        child: TextButton.icon(
                                            onPressed: () => _navigate(() {
                                                  tab = 2;
                                                }),
                                            icon: const Icon(Icons.open_in_new),
                                            label: const Text('Open task')))
                                ])));
                  }),
              ] else if (tab == 4 && !employerMode) ...[
                Card(
                    color: primaryBlue,
                    child: Padding(
                        padding: const EdgeInsets.all(18),
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text('AVAILABLE BALANCE',
                                  style: TextStyle(
                                      color: Colors.white70,
                                      fontSize: 10,
                                      letterSpacing: 1)),
                              const SizedBox(height: 7),
                              Text(balance,
                                  style: const TextStyle(
                                      color: Colors.white,
                                      fontSize: 21,
                                      fontWeight: FontWeight.bold))
                            ]))),
                _sectionTitle('Earnings overview'),
                _earningsChart(),
                _sectionTitle('Recent activity'),
                if (ledger.isEmpty)
                  _emptyCard('No payment activity yet',
                      'Approved work payments will appear here.')
                else
                  ...ledger.take(6).map((entry) => _workCard(
                      entry['memo'] as String? ?? entry['kind'] as String,
                      entry['created_at'] as String,
                      NumberFormat.currency(
                              locale: 'en_KE',
                              name: entry['currency'] as String,
                              decimalDigits: 2)
                          .format((entry['credit_minor'] as int) / 100))),
              ] else if (employerMode) ...[
                if (employerSection == 'Overview' ||
                    employerSection == 'Projects')
                  _localWorkAction(),
                if (!canManage)
                  Card(
                      color: Theme.of(context).colorScheme.surfaceContainer,
                      child: Padding(
                          padding: const EdgeInsets.all(14),
                          child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                const Text('Set up your employer workspace',
                                    style:
                                        TextStyle(fontWeight: FontWeight.w700)),
                                const SizedBox(height: 5),
                                const Text(
                                    'Create your organization to start posting work and using employer tools.',
                                    style: TextStyle(fontSize: 12)),
                                const SizedBox(height: 10),
                                FilledButton.icon(
                                    onPressed: _createWork,
                                    icon: const Icon(Icons.add),
                                    label: const Text('Create organization'))
                              ]))),
                SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                        children: [
                      'Overview',
                      'Post work',
                      'Projects',
                      'Talent',
                      'Applications',
                      'Submissions',
                      'Returned work',
                      'Workforce',
                      'Finance',
                      'Messages',
                      'Settings'
                    ]
                            .map((name) => Padding(
                                padding: const EdgeInsets.only(right: 6),
                                child: ChoiceChip(
                                    label: Text(name,
                                        style: const TextStyle(fontSize: 10)),
                                    selected: employerSection == name,
                                    onSelected: (_) {
                                      if (name == 'Post work') {
                                        _createWork();
                                      } else {
                                        _navigate(() => employerSection = name);
                                      }
                                    })))
                            .toList())),
                if (employerSection == 'Overview') ...[
                  Card(
                      color: primaryBlue,
                      child: Padding(
                          padding: const EdgeInsets.all(16),
                          child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                const Text('Welcome back!',
                                    style: TextStyle(
                                        color: Colors.white,
                                        fontSize: 17,
                                        fontWeight: FontWeight.w700)),
                                const SizedBox(height: 4),
                                const Text(
                                    'Here is your organization’s work at a glance.',
                                    style: TextStyle(
                                        color: Color(0xFFDBEAFE), fontSize: 11))
                              ]))),
                  Row(children: [
                    Expanded(
                        child: _metric('Open work',
                            '${managedListings.where((l) => l.status == 'open').length}')),
                    const SizedBox(width: 6),
                    Expanded(
                        child: _metric(
                            'Applications', '${pending.length} pending')),
                    const SizedBox(width: 6),
                    Expanded(
                        child: _metric(
                            'Submissions', '${submitted.length} review'))
                  ]),
                  _sectionTitle('Quick actions'),
                  SizedBox(
                      width: double.infinity,
                      child: FilledButton.icon(
                          onPressed: _createWork,
                          icon: const Icon(Icons.add),
                          label: const Text('Post work'))),
                  _sectionTitle('Applications to review'),
                  if (pending.isEmpty)
                    _emptyCard('You are all caught up.',
                        'New applications for your organization will appear here.')
                  else
                    ...pending.take(5).map((a) {
                      final item = findListing(a['listing']);
                      return Card(
                          color: Theme.of(context).colorScheme.surface,
                          child: Padding(
                              padding: const EdgeInsets.all(12),
                              child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                        item?.title ??
                                            'Opportunity #${a['listing']}',
                                        style: const TextStyle(
                                            fontWeight: FontWeight.bold)),
                                    Text('Worker #${a['worker']}',
                                        style: TextStyle(
                                            color: Theme.of(context)
                                                .colorScheme
                                                .onSurfaceVariant,
                                            fontSize: 12)),
                                    Row(children: [
                                      OutlinedButton.icon(
                                          onPressed: () => _decision(
                                              a['id'] as int, 'accepted'),
                                          icon:
                                              const Icon(Icons.check, size: 16),
                                          label: const Text('Accept')),
                                      TextButton(
                                          onPressed: () => _decision(
                                              a['id'] as int, 'declined'),
                                          child: const Text('Decline'))
                                    ])
                                  ])));
                    }),
                ] else if (employerSection == 'Post work') ...[
                  const Text('Create a job or task for your organization.'),
                  const SizedBox(height: 12),
                  FilledButton.icon(
                      onPressed: _createWork,
                      icon: const Icon(Icons.add),
                      label: const Text('Create work post'))
                ] else if (employerSection == 'Projects') ...[
                  _sectionTitle('Projects and milestones'),
                  ...managedListings.map((l) => Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            _workCard(
                                l.title,
                                '${l.company} · Budget ${l.escrowStatus ?? 'not funded'}',
                                l.status),
                            if (l.status == 'draft' &&
                                (l.escrowStatus == null ||
                                    l.escrowStatus == 'funding_failed'))
                              Align(
                                  alignment: Alignment.centerRight,
                                  child: TextButton.icon(
                                      onPressed: () => _fundWork(l.id),
                                      icon: const Icon(
                                          Icons.account_balance_wallet),
                                      label: const Text(
                                          'Fund & submit for admin review')))
                          ])),
                  if (managedListings.isEmpty)
                    _emptyCard(
                        'No projects yet', 'Post work to start a project.')
                ] else if (employerSection == 'Talent') ...[
                  _sectionTitle('Talent'),
                  if (employerApps.isEmpty && employerAssignments.isEmpty)
                    _emptyCard('No workers yet',
                        'Applicants and assigned workers will appear here.')
                  else
                    ...{
                      ...employerApps.map((a) => a['worker']),
                      ...employerAssignments.map((a) => a['worker'])
                    }.map((worker) => _workCard('Worker #$worker',
                        'Applications and assignments', 'View'))
                ] else if (employerSection == 'Applications') ...[
                  _sectionTitle('Applications'),
                  if (employerApps.isEmpty)
                    _emptyCard('No applications yet',
                        'Applications for your work will appear here.')
                  else
                    ...employerApps.map((a) {
                      final item = findListing(a['listing']);
                      return Card(
                          color: Theme.of(context).colorScheme.surface,
                          child: ListTile(
                              title: Text(item?.title ??
                                  'Opportunity #${a['listing']}'),
                              subtitle: Text('Worker #${a['worker']}'),
                              trailing: Text(a['status'] as String),
                              onTap: a['status'] == 'pending'
                                  ? () => _decision(a['id'] as int, 'accepted')
                                  : null));
                    })
                ] else if (employerSection == 'Submissions') ...[
                  _sectionTitle('Completed work for review'),
                  if (submitted.isEmpty)
                    _emptyCard('No submissions waiting',
                        'Worker deliverables will appear here.')
                  else
                    ...submitted.map((a) {
                      final item = findListing(a['listing']);
                      final latest = submissions
                          .where((submission) =>
                              submission['assignment'] == a['id'])
                          .fold<Map<String, dynamic>?>(
                              null,
                              (best, current) => best == null ||
                                      (current['revision_number'] as int) >
                                          (best['revision_number'] as int)
                                  ? current
                                  : best);
                      final reviewBusy = reviewSubmitting.contains(a['id']);
                      return Card(
                          color: Theme.of(context).colorScheme.surface,
                          child: Padding(
                              padding: const EdgeInsets.all(12),
                              child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                        item?.title ?? 'Assignment #${a['id']}',
                                        style: const TextStyle(
                                            fontWeight: FontWeight.w700)),
                                    Text('Worker #${a['worker']}'),
                                    if (a['work_mode'] == 'onsite')
                                      _attendanceLog(a),
                                    if (latest != null) ...[
                                      const SizedBox(height: 6),
                                      Text(latest['message'] as String),
                                      if ((latest['deliverable_url'] as String?)
                                              ?.isNotEmpty ==
                                          true)
                                        SelectableText(
                                            latest['deliverable_url'] as String)
                                    ],
                                    Row(children: [
                                      TextButton.icon(
                                          onPressed: reviewBusy
                                              ? null
                                              : () => _review(
                                                  a['id'] as int, 'approve'),
                                          icon: reviewBusy
                                              ? const SizedBox(
                                                  width: 16,
                                                  height: 16,
                                                  child:
                                                      CircularProgressIndicator(
                                                          strokeWidth: 2))
                                              : const Icon(Icons.check,
                                                  color: Colors.green),
                                          label: Text(reviewBusy
                                              ? 'Saving review…'
                                              : 'Approve')),
                                      TextButton.icon(
                                          onPressed: reviewBusy
                                              ? null
                                              : () => _review(
                                                  a['id'] as int, 'revision'),
                                          icon: const Icon(Icons.replay,
                                              color: primaryBlue),
                                          label:
                                              const Text('Request revision')),
                                      TextButton.icon(
                                          onPressed: reviewBusy
                                              ? null
                                              : () => _review(
                                                  a['id'] as int, 'reject'),
                                          icon: const Icon(Icons.close,
                                              color: Colors.red),
                                          label: const Text('Reject'))
                                    ])
                                  ])));
                    })
                ] else if (employerSection == 'Returned work') ...[
                  _sectionTitle('Returned work center'),
                  if (returnedAssignments.isEmpty)
                    _emptyCard('No returned assignments',
                        'Assignments returned by workers will appear here for review and resolution.')
                  else
                    ...returnedAssignments.map((assignment) {
                      final listing = findListing(assignment['listing']);
                      final returnCase = Map<String, dynamic>.from(
                          assignment['return_case'] as Map);
                      final caseId = returnCase['id'] as int;
                      final events = (returnCase['events'] as List? ?? const [])
                          .cast<Map<String, dynamic>>();
                      final applicants = employerApps
                          .where((app) =>
                              app['listing'] == assignment['listing'] &&
                              app['worker'] != assignment['worker'] &&
                              app['status'] == 'pending')
                          .toList();
                      return Card(
                          color: Theme.of(context).colorScheme.surface,
                          child: Padding(
                              padding: const EdgeInsets.all(12),
                              child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Row(children: [
                                      Expanded(
                                          child: Text(
                                              listing?.title ??
                                                  'Assignment #${assignment['id']}',
                                              style: const TextStyle(
                                                  fontWeight:
                                                      FontWeight.w700))),
                                      Chip(
                                          label: Text((returnCase['status']
                                                      as String? ??
                                                  'unresolved')
                                              .replaceAll('_', ' ')))
                                    ]),
                                    Text('Worker #${assignment['worker']}'),
                                    const SizedBox(height: 6),
                                    Text(
                                        'Reason: ${returnCase['reason'] as String? ?? assignment['return_reason'] as String? ?? 'No reason supplied.'}'),
                                    if (returnCase['employer_notes']
                                            is String &&
                                        (returnCase['employer_notes'] as String)
                                            .isNotEmpty)
                                      Padding(
                                          padding:
                                              const EdgeInsets.only(top: 6),
                                          child: Text(
                                              'Latest employer note: ${returnCase['employer_notes']}')),
                                    if (events.isNotEmpty) ...[
                                      const SizedBox(height: 8),
                                      ExpansionTile(
                                          tilePadding: EdgeInsets.zero,
                                          title: const Text('Return history'),
                                          children: events
                                              .map((event) => ListTile(
                                                  dense: true,
                                                  title: Text((event['action']
                                                              as String? ??
                                                          'update')
                                                      .replaceAll('_', ' ')),
                                                  subtitle: Text(event['message']
                                                          as String? ??
                                                      ''),
                                                  trailing:
                                                      Text(event['created_at'] as String? ?? '',
                                                          style: const TextStyle(
                                                              fontSize: 9))))
                                              .toList())
                                    ],
                                    Wrap(spacing: 4, runSpacing: 2, children: [
                                      TextButton(
                                          onPressed: () => _returnedWorkAction(
                                              caseId, 'message', applicants),
                                          child: const Text('Message worker')),
                                      TextButton(
                                          onPressed: () => _returnedWorkAction(
                                              caseId, 'offer_back', applicants),
                                          child: const Text('Offer back')),
                                      TextButton(
                                          onPressed: () => _returnedWorkAction(
                                              caseId, 'resolve', applicants),
                                          child: const Text('Resolve')),
                                      if (applicants.isNotEmpty)
                                        TextButton(
                                            onPressed: () =>
                                                _returnedWorkAction(caseId,
                                                    'reassign', applicants),
                                            child: const Text('Reassign')),
                                      TextButton(
                                          onPressed: () => _returnedWorkAction(
                                              caseId, 'escalate', applicants),
                                          child: const Text('Escalate')),
                                    ])
                                  ])));
                    })
                ] else if (employerSection == 'Workforce') ...[
                  _sectionTitle('Workforce'),
                  ...memberships
                      .where((m) =>
                          m['is_active'] == true &&
                          orgIds.contains(m['organization']))
                      .map((m) => _workCard(m['organization_name'] as String,
                          'Organization team membership', m['role'] as String))
                ] else if (employerSection == 'Finance') ...[
                  _sectionTitle('Organization finance'),
                  if (orgWallets.isEmpty)
                    _emptyCard('No organization wallet yet',
                        'Organization balances will appear here when configured.')
                  else
                    ...orgWallets.map((w) => _workCard(
                        w['currency'] as String,
                        isMockFinance
                            ? 'Simulated organization balance; no money moved'
                            : 'Organization balance',
                        NumberFormat.currency(
                                locale: 'en_KE',
                                name: w['currency'] as String,
                                decimalDigits: 2)
                            .format((w['balance_minor'] as int) / 100))),
                  _sectionTitle('Work payment status'),
                  if (employerAssignments
                      .where((a) => a['payment_status'] != 'not_due')
                      .isEmpty)
                    _emptyCard('No work payments due yet',
                        'Approved submissions start an automatic M-Pesa payout.')
                  else
                    ...employerAssignments
                        .where((a) => a['payment_status'] != 'not_due')
                        .map((a) {
                      final item = findListing(a['listing']);
                      final paid = a['payment_status'] == 'paid';
                      final paymentStatus = a['payment_status'] == 'pending'
                          ? 'M-Pesa processing'
                          : a['payment_status'] == 'failed'
                              ? 'Payout failed'
                              : 'Paid · ${a['payment_reference'] ?? ''}';
                      return Card(
                          color: Theme.of(context).colorScheme.surface,
                          child: ListTile(
                              title:
                                  Text(item?.title ?? 'Assignment #${a['id']}'),
                              subtitle: Text(a['payment_mode'] == 'mock' && paid
                                  ? '$paymentStatus; mock only, no money moved'
                                  : paymentStatus),
                              trailing: paid
                                  ? const Icon(Icons.check_circle,
                                      color: Colors.green)
                                  : const Icon(Icons.schedule,
                                      color: primaryBlue)));
                    }),
                  _sectionTitle('Recent transactions'),
                  if (orgLedger.isEmpty)
                    _emptyCard('No transactions recorded',
                        'Organization payments and expenditure will appear here.')
                  else
                    ...orgLedger.take(8).map((e) => _workCard(
                        e['memo'] as String? ?? e['kind'] as String,
                        e['created_at'] as String,
                        NumberFormat.currency(
                                locale: 'en_KE',
                                name: e['currency'] as String,
                                decimalDigits: 2)
                            .format(((e['credit_minor'] as int) -
                                    (e['debit_minor'] as int)) /
                                100)))
                ] else ...[
                  _sectionTitle('Messages'),
                  if (employerAssignments.isEmpty)
                    const Text('No assigned work yet.'),
                  for (final job in employerAssignments)
                    if (job['worker'] != null) conversation(job)
                ],
              ] else ...[
                _sectionTitle('Earnings overview'),
                _earningsChart(),
              ],
            ]));
  }

  Widget _earningsChart() {
    final allPaid = ledger
        .where((e) =>
            e['kind'] == 'work_payment' && (e['credit_minor'] as int) > 0)
        .toList();
    if (allPaid.isEmpty)
      return _emptyCard('No earnings history yet',
          'Your chart will appear after a work payment is recorded.');
    final personalWallets =
        wallets.where((w) => w['organization'] == null).toList();
    final currency = personalWallets.isNotEmpty
        ? personalWallets.first['currency'] as String
        : allPaid.first['currency'] as String;
    final paid = allPaid.where((e) => e['currency'] == currency).toList();
    final days = List.generate(7, (i) {
      final day = DateTime.now().subtract(Duration(days: 6 - i));
      return DateTime(day.year, day.month, day.day);
    });
    final totals = days.map((day) {
      final next = day.add(const Duration(days: 1));
      return paid.where((e) {
        final date = DateTime.parse(e['created_at'] as String).toLocal();
        return !date.isBefore(day) && date.isBefore(next);
      }).fold<int>(0, (sum, e) => sum + (e['credit_minor'] as int));
    }).toList();
    final maximum = totals.reduce((a, b) => a > b ? a : b);
    if (maximum == 0)
      return _emptyCard('No earnings in the last seven days',
          'Your recent work payments will appear here.');
    return SizedBox(
      height: 145,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: List.generate(7, (i) {
          final barHeight = totals[i] == 0 ? 4.0 : 100.0 * totals[i] / maximum;
          return Expanded(
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 4),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  Container(
                      height: barHeight,
                      decoration: BoxDecoration(
                          color: i == 6 ? primaryBlue : const Color(0xFFBFDBFE),
                          borderRadius: const BorderRadius.vertical(
                              top: Radius.circular(5)))),
                  const SizedBox(height: 5),
                  Text(['M', 'T', 'W', 'T', 'F', 'S', 'S'][days[i].weekday - 1],
                      style: TextStyle(fontSize: 9, color: Colors.blueGrey)),
                ],
              ),
            ),
          );
        }),
      ),
    );
  }

  Widget _metric(String title, String value) => Card(
      color: Theme.of(context).colorScheme.surface,
      child: Padding(
          padding: const EdgeInsets.all(15),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(title,
                style: TextStyle(
                    color: Theme.of(context).colorScheme.onSurfaceVariant,
                    fontSize: 12)),
            const SizedBox(height: 6),
            Text(value,
                style:
                    const TextStyle(fontSize: 20, fontWeight: FontWeight.bold))
          ])));
  Widget _sectionTitle(String title) => Padding(
      padding: const EdgeInsets.fromLTRB(2, 22, 2, 8),
      child: Text(title,
          style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)));
  Widget _emptyCard(String title, String body) => Card(
      color: Theme.of(context).colorScheme.surface,
      child: Padding(
          padding: const EdgeInsets.all(16),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(title, style: const TextStyle(fontWeight: FontWeight.bold)),
            const SizedBox(height: 5),
            Text(body,
                style: TextStyle(
                    color: Theme.of(context).colorScheme.onSurfaceVariant,
                    height: 1.4))
          ])));
  Widget _workCard(String title, String subtitle, String status) => Card(
      color: Theme.of(context).colorScheme.surface,
      child: ListTile(
          leading: const CircleAvatar(
              backgroundColor: Color(0xFFDBEAFE),
              child: Icon(Icons.work_outline, color: primaryBlue, size: 19)),
          title: Text(title,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontWeight: FontWeight.w700)),
          subtitle: Text(subtitle),
          trailing: Text(status,
              style: const TextStyle(
                  color: primaryBlue,
                  fontWeight: FontWeight.w700,
                  fontSize: 11))));
  @override
  Widget build(BuildContext context) {
    final visible = listings
        .where((item) => '${item.title} ${item.company} ${item.description}'
            .toLowerCase()
            .contains(search.toLowerCase()))
        .toList();
    const categoryData = <(String, IconData)>[
      ('AI & Data', Icons.psychology_outlined),
      ('Development', Icons.code_rounded),
      ('Design', Icons.palette_outlined),
      ('Writing', Icons.edit_note_rounded),
      ('Support', Icons.headphones_outlined),
      ('Marketing', Icons.bar_chart_rounded)
    ];
    if (restorePending && token != null && workspaceError != null) {
      return Scaffold(
          body: Center(
              child: ElevatedButton(
                  onPressed: _loadWorkspace,
                  child: const Text('Retry workspace'))));
    }
    if (restorePending && (loading || token != null)) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }
    return Scaffold(
      appBar: AppBar(
          titleSpacing: 12,
          title: Row(children: [
            const DwpBrandMark(size: 32),
            const SizedBox(width: 8),
            Expanded(
              child: tab == 0
                  ? const Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Text('DWP',
                            style: TextStyle(
                                fontSize: 14, fontWeight: FontWeight.w800)),
                        Text('Digital Work Platform',
                            style: TextStyle(
                                fontSize: 8, color: Color(0xFF64748B))),
                      ],
                    )
                  : Text(
                      employerMode
                          ? 'Employer · $employerSection'
                          : 'Worker dashboard',
                      style: const TextStyle(
                          fontSize: 15, fontWeight: FontWeight.w600),
                      overflow: TextOverflow.ellipsis),
            ),
          ]),
          actions: [
            IconButton(
              tooltip: Theme.of(context).brightness == Brightness.dark
                  ? 'Use light mode'
                  : 'Use dark mode',
              onPressed: changingTheme ? null : _toggleAppearance,
              icon: Icon(Theme.of(context).brightness == Brightness.dark
                  ? Icons.light_mode_outlined
                  : Icons.dark_mode_outlined),
            ),
            if (tab == 0 && MediaQuery.sizeOf(context).width >= 440)
              TextButton(
                  onPressed: () {
                    final target = opportunitiesKey.currentContext;
                    if (target != null)
                      Scrollable.ensureVisible(target,
                          duration: const Duration(milliseconds: 350));
                  },
                  child: const Text('Find work')),
            if (token == null) ...[
              TextButton(onPressed: _login, child: const Text('Sign in')),
              TextButton(onPressed: _register, child: const Text('Sign up'))
            ] else
              TextButton(
                  onPressed: () {
                    if (tab == 0) {
                      _navigate(() => tab = 1);
                      _loadWorkspace();
                    } else {
                      _navigate(() => tab = 0);
                    }
                  },
                  child: Text(tab == 0 ? 'My work' : 'Explore')),
            if (token != null)
              IconButton(
                  tooltip: 'Log out',
                  onPressed: _logout,
                  icon: const Icon(Icons.logout_outlined, size: 19)),
            const SizedBox(width: 4)
          ]),
      body: tab == 0
          ? RefreshIndicator(
              onRefresh: _load,
              child: CustomScrollView(slivers: [
                if (sessionExpired && token == null)
                  SliverToBoxAdapter(
                      child: ListTile(
                    title: const Text('Your session expired'),
                    subtitle: const Text(
                        'Sign in again to see nearby jobs and your workspace.'),
                    trailing: FilledButton(
                        onPressed: _login, child: const Text('Sign in again')),
                  )),
                if (token != null && employerMode)
                  SliverToBoxAdapter(
                      child: Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 16),
                          child: _localWorkAction())),
                if (token != null && !employerMode)
                  SliverToBoxAdapter(
                      child: Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 16),
                          child: _nearbyButton())),
                SliverToBoxAdapter(
                    child: Container(
                        margin: const EdgeInsets.fromLTRB(12, 10, 12, 12),
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                            color:
                                Theme.of(context).colorScheme.surfaceContainer,
                            borderRadius: BorderRadius.circular(12)),
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text('THE FUTURE OF WORK',
                                  style: TextStyle(
                                      color: primaryBlue,
                                      fontSize: 11,
                                      fontWeight: FontWeight.w600)),
                              const SizedBox(height: 9),
                              const Text('Work without\nboundaries.',
                                  style: TextStyle(
                                      fontSize: 30,
                                      height: 1.08,
                                      fontWeight: FontWeight.w700,
                                      letterSpacing: -.7)),
                              const SizedBox(height: 8),
                              Text(
                                  'Connect with global opportunities, find skilled talent and get work done seamlessly.',
                                  style: TextStyle(
                                      color: Theme.of(context)
                                          .colorScheme
                                          .onSurfaceVariant,
                                      height: 1.45,
                                      fontSize: 12)),
                              const SizedBox(height: 13),
                              SizedBox(
                                  width: double.infinity,
                                  height: 39,
                                  child: FilledButton(
                                      onPressed: () {
                                        final target =
                                            opportunitiesKey.currentContext;
                                        if (target != null)
                                          Scrollable.ensureVisible(target,
                                              duration: const Duration(
                                                  milliseconds: 350));
                                      },
                                      child: const Text('Find work',
                                          style: TextStyle(
                                              fontSize: 12,
                                              fontWeight: FontWeight.w600)))),
                              const SizedBox(height: 7),
                              SizedBox(
                                  width: double.infinity,
                                  height: 39,
                                  child: OutlinedButton(
                                      onPressed: () {
                                        if (token == null) {
                                          _register();
                                        } else {
                                          _login();
                                        }
                                      },
                                      style: OutlinedButton.styleFrom(
                                          foregroundColor: primaryBlue,
                                          side: const BorderSide(
                                              color: Color(0xFFD3DCE9))),
                                      child: const Text('Post a job',
                                          style: TextStyle(fontSize: 12)))),
                              const SizedBox(height: 12),
                              ClipRRect(
                                  borderRadius: BorderRadius.circular(10),
                                  child: Image.asset(
                                      'assets/workplatform-hero.png',
                                      fit: BoxFit.cover,
                                      width: double.infinity,
                                      height: 220,
                                      semanticLabel:
                                          'A connected network of employers and workers sharing opportunities on a digital platform.')),
                            ]))),
                SliverToBoxAdapter(
                    child: Padding(
                        padding: const EdgeInsets.fromLTRB(12, 4, 12, 8),
                        child: Column(children: [
                          const Text('Explore work categories',
                              style: TextStyle(
                                  fontSize: 13, fontWeight: FontWeight.w600)),
                          const SizedBox(height: 8),
                          GridView.builder(
                              shrinkWrap: true,
                              physics: const NeverScrollableScrollPhysics(),
                              itemCount: categoryData.length,
                              gridDelegate:
                                  const SliverGridDelegateWithFixedCrossAxisCount(
                                      crossAxisCount: 2,
                                      mainAxisExtent: 56,
                                      crossAxisSpacing: 7,
                                      mainAxisSpacing: 7),
                              itemBuilder: (context, index) {
                                final item = categoryData[index];
                                return Material(
                                    color:
                                        Theme.of(context).colorScheme.surface,
                                    borderRadius: BorderRadius.circular(8),
                                    child: InkWell(
                                        borderRadius: BorderRadius.circular(8),
                                        onTap: () {
                                          _navigate(() {
                                            search = item.$1;
                                            searchController.text = search;
                                          });
                                          final target =
                                              opportunitiesKey.currentContext;
                                          if (target != null)
                                            Scrollable.ensureVisible(target,
                                                duration: const Duration(
                                                    milliseconds: 350));
                                        },
                                        child: Container(
                                            decoration: BoxDecoration(
                                                border: Border.all(
                                                    color: const Color(
                                                        0xFFDBE1E8)),
                                                borderRadius:
                                                    BorderRadius.circular(8)),
                                            child: Column(
                                                mainAxisAlignment:
                                                    MainAxisAlignment.center,
                                                children: [
                                                  Icon(item.$2,
                                                      size: 18,
                                                      color: primaryBlue),
                                                  const SizedBox(height: 4),
                                                  Text(item.$1,
                                                      style: const TextStyle(
                                                          fontSize: 10))
                                                ]))));
                              })
                        ]))),
                SliverToBoxAdapter(
                    child: Padding(
                        padding: const EdgeInsets.fromLTRB(14, 13, 14, 10),
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              TextField(
                                  controller: searchController,
                                  onChanged: (value) =>
                                      _navigate(() => search = value),
                                  decoration: InputDecoration(
                                      hintText: 'Role, skill, or company',
                                      prefixIcon: const Icon(Icons.search),
                                      filled: true,
                                      fillColor:
                                          Theme.of(context).colorScheme.surface,
                                      border: OutlineInputBorder(
                                          borderRadius:
                                              BorderRadius.circular(10),
                                          borderSide: BorderSide(
                                              color: Theme.of(context)
                                                  .colorScheme
                                                  .outlineVariant)),
                                      enabledBorder: OutlineInputBorder(
                                          borderRadius:
                                              BorderRadius.circular(10),
                                          borderSide: BorderSide(
                                              color: Theme.of(context)
                                                  .colorScheme
                                                  .outlineVariant)))),
                              const SizedBox(height: 15),
                              Text('${visible.length} opportunities to explore',
                                  key: opportunitiesKey,
                                  style: const TextStyle(
                                      fontWeight: FontWeight.w700,
                                      fontSize: 16))
                            ]))),
                if (loading)
                  const SliverFillRemaining(
                      child: Center(child: CircularProgressIndicator()))
                else if (error != null)
                  SliverFillRemaining(
                      child: Center(
                          child: Padding(
                              padding: const EdgeInsets.all(24),
                              child: Column(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    const Icon(Icons.wifi_off, size: 35),
                                    const SizedBox(height: 12),
                                    Text(error!, textAlign: TextAlign.center),
                                    const SizedBox(height: 12),
                                    FilledButton(
                                        onPressed: _load,
                                        child: const Text('Try again'))
                                  ]))))
                else if (visible.isEmpty)
                  const SliverFillRemaining(
                      child: Center(child: Text('No opportunities found yet.')))
                else
                  SliverPadding(
                      padding: const EdgeInsets.fromLTRB(18, 0, 18, 24),
                      sliver: SliverList.builder(
                          itemCount: visible.length,
                          itemBuilder: (context, index) {
                            final item = visible[index];
                            return Padding(
                                padding: const EdgeInsets.only(bottom: 12),
                                child: Card(
                                    color:
                                        Theme.of(context).colorScheme.surface,
                                    elevation: 0,
                                    shape: RoundedRectangleBorder(
                                        borderRadius: BorderRadius.circular(12),
                                        side: BorderSide(
                                            color: Theme.of(context)
                                                .colorScheme
                                                .outlineVariant)),
                                    child: Padding(
                                        padding: const EdgeInsets.all(16),
                                        child: Column(
                                            crossAxisAlignment:
                                                CrossAxisAlignment.start,
                                            children: [
                                              Row(children: [
                                                CircleAvatar(
                                                    backgroundColor:
                                                        const Color(0xFFDBEAFE),
                                                    foregroundColor:
                                                        primaryBlue,
                                                    child: Text(
                                                        item.company.isNotEmpty
                                                            ? item.company[0]
                                                                .toUpperCase()
                                                            : 'W')),
                                                const SizedBox(width: 10),
                                                Expanded(
                                                    child: Text(item.company,
                                                        style: TextStyle(
                                                            color: Colors
                                                                .grey.shade700,
                                                            fontSize: 12))),
                                                Icon(Icons.verified_rounded,
                                                    size: 17,
                                                    color:
                                                        const Color(0xFF16A34A))
                                              ]),
                                              const SizedBox(height: 13),
                                              Text(item.title,
                                                  style: const TextStyle(
                                                      fontWeight:
                                                          FontWeight.w700,
                                                      fontSize: 17)),
                                              const SizedBox(height: 7),
                                              Text(item.description,
                                                  maxLines: 3,
                                                  overflow:
                                                      TextOverflow.ellipsis,
                                                  style: TextStyle(
                                                      color: Theme.of(context)
                                                          .colorScheme
                                                          .onSurfaceVariant,
                                                      height: 1.4,
                                                      fontSize: 12)),
                                              if (_deviceRequirementSummary(
                                                      item)
                                                  .isNotEmpty) ...[
                                                const SizedBox(height: 8),
                                                Row(
                                                    crossAxisAlignment:
                                                        CrossAxisAlignment
                                                            .start,
                                                    children: [
                                                      const Icon(
                                                          Icons
                                                              .devices_outlined,
                                                          size: 15,
                                                          color: primaryBlue),
                                                      const SizedBox(width: 5),
                                                      Expanded(
                                                          child: Text(
                                                              _deviceRequirementSummary(
                                                                  item),
                                                              style: TextStyle(
                                                                  color: Theme.of(
                                                                          context)
                                                                      .colorScheme
                                                                      .primary,
                                                                  fontSize:
                                                                      11)))
                                                    ])
                                              ],
                                              const SizedBox(height: 13),
                                              Row(children: [
                                                Icon(Icons.public,
                                                    size: 15,
                                                    color: Theme.of(context)
                                                        .colorScheme
                                                        .onSurfaceVariant),
                                                const SizedBox(width: 5),
                                                Text(item.mode,
                                                    style: TextStyle(
                                                        color: Colors
                                                            .grey.shade700,
                                                        fontSize: 11)),
                                                const Spacer(),
                                                Text(item.pay,
                                                    style: TextStyle(
                                                        fontWeight:
                                                            FontWeight.bold,
                                                        color: Theme.of(context)
                                                            .colorScheme
                                                            .primary))
                                              ]),
                                              const SizedBox(height: 13),
                                              SizedBox(
                                                  width: double.infinity,
                                                  child: OutlinedButton(
                                                      onPressed: () =>
                                                          _apply(item),
                                                      child: Text(item.access ==
                                                              'managed'
                                                          ? 'Managed assignment'
                                                          : 'Apply for this work'))),
                                            ]))));
                          }))
              ]))
          : _workspaceView(),
      bottomNavigationBar: tab == 0
          ? null
          : NavigationBar(
              selectedIndex: employerMode
                  ? math.max(
                      0,
                      [
                        'Overview',
                        'Projects',
                        'Applications',
                        'Returned work',
                        'Finance',
                        'Settings'
                      ].indexOf(employerSection))
                  : tab - 1,
              onDestinationSelected: (value) {
                var openSettings = false;
                if (employerMode) {
                  const sections = [
                    'Overview',
                    'Projects',
                    'Applications',
                    'Returned work',
                    'Finance',
                    'Settings'
                  ];
                  openSettings = sections[value] == 'Settings';
                  _navigate(() {
                    tab = 1;
                    employerSection = sections[value];
                  });
                } else {
                  _navigate(() => tab = value + 1);
                  openSettings = value == 4;
                }
                if (openSettings) {
                  _loadAccountSettings();
                } else {
                  _loadWorkspace();
                }
              },
              destinations: employerMode
                  ? const [
                      NavigationDestination(
                          icon: Icon(Icons.dashboard_outlined),
                          label: 'Overview'),
                      NavigationDestination(
                          icon: Icon(Icons.folder_outlined), label: 'Projects'),
                      NavigationDestination(
                          icon: Icon(Icons.description_outlined),
                          label: 'Applications'),
                      NavigationDestination(
                          icon: Icon(Icons.assignment_return_outlined),
                          label: 'Returns'),
                      NavigationDestination(
                          icon: Icon(Icons.account_balance_wallet_outlined),
                          label: 'Finance'),
                      NavigationDestination(
                          icon: Icon(Icons.settings_outlined),
                          label: 'Settings')
                    ]
                  : const [
                      NavigationDestination(
                          icon: Icon(Icons.dashboard_outlined),
                          label: 'Overview'),
                      NavigationDestination(
                          icon: Icon(Icons.work_outline), label: 'Tasks'),
                      NavigationDestination(
                          icon: Icon(Icons.description_outlined),
                          label: 'Applications'),
                      NavigationDestination(
                          icon: Icon(Icons.account_balance_wallet_outlined),
                          label: 'Earnings'),
                      NavigationDestination(
                          icon: Icon(Icons.settings_outlined),
                          label: 'Settings')
                    ]),
    );
  }
}
