import 'dart:convert';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';
import 'package:intl/intl.dart';

const apiBase = String.fromEnvironment('DWP_API_URL',
    defaultValue: 'http://10.0.2.2:8000/api/v1');
const primaryBlue = Color(0xFF2563EB);

void main() => runApp(const DigitalWorkPlatformApp());

class DigitalWorkPlatformApp extends StatelessWidget {
  const DigitalWorkPlatformApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'Digital Work Platform',
        debugShowCheckedModeBanner: false,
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
      required this.currency,
      required this.compensation,
      required this.mode,
      required this.access,
      required this.status});
  final int id;
  final String title;
  final String company;
  final String description;
  final String currency;
  final int compensation;
  final String mode;
  final String access;
  final String status;
  factory Listing.fromJson(Map<String, dynamic> json) => Listing(
      id: json['id'] as int,
      title: json['title'] as String,
      company: json['organization_name'] as String? ?? 'Organization',
      description: json['description'] as String,
      currency: json['currency'] as String,
      compensation: json['compensation_minor'] as int,
      mode: json['work_mode'] as String,
      access: json['access_mode'] as String,
      status: json['status'] as String? ?? 'open');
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

class _MarketplaceScreenState extends State<MarketplaceScreen> {
  List<Listing> listings = [];
  bool loading = true;
  String? error;
  String? token;
  String search = '';
  int tab = 0;
  bool workspaceLoading = false;
  bool employerMode = false;
  String employerSection = 'Overview';
  int? userId;
  Future<String?>? refreshInFlight;
  List<Map<String, dynamic>> applications = [],
      assignments = [],
      wallets = [],
      memberships = [],
      ledger = [];
  final GlobalKey opportunitiesKey = GlobalKey();
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      token = prefs.getString('access');
      if (token != null && mounted) setState(() => tab = 1);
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
      if (token != null) await _loadWorkspace();
    } catch (e) {
      if (mounted)
        setState(() {
          error = e.toString();
          loading = false;
        });
    }
  }

  Future<bool?> _chooseAccountType(String action) => showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
            title: Text(action == 'login' ? 'Welcome back!' : 'Join us today'),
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

  Future<void> _logout() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('access');
    await prefs.remove('refresh');
    if (!mounted) return;
    setState(() {
      token = null;
      tab = 0;
      employerMode = false;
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
              title: const Text('Welcome back'),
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
      final response = await http.post(Uri.parse('$apiBase/auth/token/'),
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
                title: const Text('Create your account'),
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
            'password': values[3]
          }));
      if (response.statusCode >= 400) {
        final body = jsonDecode(response.body);
        final detail = body is Map
            ? body.values.expand((v) => v is List ? v : [v]).join(' ')
            : 'Could not create your account.';
        throw Exception(detail);
      }
      final pair = await http.post(Uri.parse('$apiBase/auth/token/'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({'username': values[2], 'password': values[3]}));
      if (pair.statusCode >= 400)
        throw Exception('Account created. Please sign in to continue.');
      final body = jsonDecode(pair.body) as Map<String, dynamic>;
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

  Future<void> _apply(Listing item) async {
    if (item.access == 'managed') {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('This opportunity is filled by employer assignment.')));
      return;
    }
    if (token == null) {
      await _login();
      return;
    }
    try {
      final response = await http.post(Uri.parse('$apiBase/applications/'),
          headers: {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer $token'
          },
          body: jsonEncode({
            'listing': item.id,
            'proposal': 'I am interested in this opportunity.'
          }));
      if (response.statusCode >= 400)
        throw Exception('Could not send application.');
      if (mounted)
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('Application sent.')));
    } catch (e) {
      if (mounted)
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.toString())));
    }
  }

  Future<dynamic> _authorizedGet(String path) async {
    var response = await http.get(Uri.parse('$apiBase$path'),
        headers: {'Authorization': 'Bearer $token'});
    if (response.statusCode == 401) {
      final renewed = await _refreshAccessToken();
      if (renewed != null)
        response = await http.get(Uri.parse('$apiBase$path'),
            headers: {'Authorization': 'Bearer $renewed'});
    }
    if (response.statusCode >= 400)
      throw Exception(response.statusCode == 401
          ? 'Your session expired. Please sign in again.'
          : 'Workspace request failed ($path, ${response.statusCode}).');
    return jsonDecode(response.body);
  }

  Future<String?> _refreshAccessToken() async {
    if (refreshInFlight != null) return refreshInFlight;
    final pending = () async {
      final prefs = await SharedPreferences.getInstance();
      final refresh = prefs.getString('refresh');
      if (refresh == null) {
        await prefs.remove('access');
        token = null;
        return null;
      }
      try {
        final response = await http.post(
            Uri.parse('$apiBase/auth/token/refresh/'),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode({'refresh': refresh}));
        if (response.statusCode >= 400) {
          await prefs.remove('access');
          await prefs.remove('refresh');
          token = null;
          return null;
        }
        final body = jsonDecode(response.body) as Map<String, dynamic>;
        final access = body['access'] as String;
        token = access;
        await prefs.setString('access', access);
        if (body['refresh'] is String)
          await prefs.setString('refresh', body['refresh'] as String);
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
  Future<void> _loadWorkspace() async {
    if (token == null) return;
    setState(() => workspaceLoading = true);
    try {
      final values = await Future.wait([
        _authorizedGet('/me/'),
        _authorizedGet('/applications/'),
        _authorizedGet('/assignments/'),
        _authorizedGet('/wallet/'),
        _authorizedGet('/memberships/'),
        _authorizedGet('/listings/'),
        _authorizedGet('/ledger/?scope=personal'),
        _authorizedGet('/ledger/?scope=organization')
      ]);
      if (!mounted) return;
      setState(() {
        userId = values[0]['id'] as int?;
        applications = _results(values[1]);
        assignments = _results(values[2]);
        wallets = (values[3] as List).cast<Map<String, dynamic>>();
        memberships = _results(values[4]);
        listings =
            _results(values[5]).map((item) => Listing.fromJson(item)).toList();
        ledger = [..._results(values[6]), ..._results(values[7])];
      });
    } catch (e) {
      if (mounted)
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(e.toString())));
    } finally {
      if (mounted) setState(() => workspaceLoading = false);
    }
  }

  Future<void> _decision(int id, String decision) async {
    final response = await http.post(
        Uri.parse('$apiBase/applications/$id/decision/'),
        headers: {
          'Content-Type': 'application/json',
          'Authorization': 'Bearer $token'
        },
        body: jsonEncode({'decision': decision}));
    if (response.statusCode >= 400) {
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text('Could not update this application.')));
      return;
    }
    await _loadWorkspace();
  }

  Future<void> _review(int id, String decision) async {
    final response = await http.post(
        Uri.parse('$apiBase/assignments/$id/review/'),
        headers: {
          'Content-Type': 'application/json',
          'Authorization': 'Bearer $token'
        },
        body: jsonEncode({
          'decision': decision,
          'note': decision == 'approve'
              ? 'Approved.'
              : 'Please make the requested changes and resubmit.'
        }));
    if (response.statusCode >= 400) {
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Could not review this submission.')));
      return;
    }
    await _loadWorkspace();
  }

  Future<void> _createWork() async {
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
    if (categories.isEmpty || !mounted) return;
    final title = TextEditingController();
    final description = TextEditingController();
    final pay = TextEditingController();
    int organization = orgs.first['organization'] as int;
    int category = categories.first['id'] as int;
    final values = await showDialog<List<dynamic>>(
        context: context,
        builder: (context) => StatefulBuilder(
            builder: (context, setDialog) => AlertDialog(
                    title: const Text('Post work'),
                    content: SingleChildScrollView(
                        child:
                            Column(mainAxisSize: MainAxisSize.min, children: [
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
                          decoration:
                              const InputDecoration(labelText: 'Pay (KES)')),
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
                          onChanged: (v) => setDialog(() => category = v!))
                    ])),
                    actions: [
                      TextButton(
                          onPressed: () => Navigator.pop(context),
                          child: const Text('Cancel')),
                      FilledButton(
                          onPressed: () => Navigator.pop(context, [
                                title.text,
                                description.text,
                                pay.text,
                                organization,
                                category
                              ]),
                          child: const Text('Publish work'))
                    ])));
    if (values == null || values[0].toString().trim().isEmpty || !mounted)
      return;
    final response = await http.post(Uri.parse('$apiBase/listings/'),
        headers: {
          'Content-Type': 'application/json',
          'Authorization': 'Bearer $token'
        },
        body: jsonEncode({
          'organization': values[3],
          'category': values[4],
          'title': values[0],
          'description': values[1],
          'requirements': '',
          'compensation_minor':
              ((double.tryParse(values[2].toString()) ?? 0) * 100).round(),
          'currency': 'KES',
          'access_mode': 'hybrid',
          'work_mode': 'remote',
          'location': '',
          'status': 'draft'
        }));
    if (!mounted) return;
    if (response.statusCode >= 400) {
      ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Could not create the work post.')));
      return;
    }
    final createdListing = jsonDecode(response.body) as Map<String, dynamic>;
    final published = await http.post(
      Uri.parse('$apiBase/listings/${createdListing['id']}/publish/'),
      headers: {'Authorization': 'Bearer $token'},
    );
    if (published.statusCode >= 400) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Work was saved, but could not be published.')));
      return;
    }
    setState(() => employerSection = 'Projects');
    await _loadWorkspace();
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
    if (workspaceLoading)
      return const Center(child: CircularProgressIndicator());
    final canManage = memberships.any((m) =>
        m['is_active'] == true && ['owner', 'manager'].contains(m['role']));
    final ownAssignments =
        assignments.where((a) => a['worker'] == userId).toList();
    final ownApplications =
        applications.where((a) => a['worker'] == userId).toList();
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
    final personalWallets =
        wallets.where((w) => w['organization'] == null).toList();
    final balance = personalWallets.isEmpty
        ? 'No wallet yet'
        : personalWallets
            .map((w) => NumberFormat.currency(
                    locale: 'en_KE',
                    name: w['currency'] as String,
                    decimalDigits: 2)
                .format((w['balance_minor'] as int) / 100))
            .join('  ·  ');
    final openListings =
        listings.where((l) => l.status == 'open').take(3).toList();
    final isWorkerOverview = tab == 1 && !employerMode;
    final pageTitle = tab == 2
        ? 'My tasks'
        : tab == 3
            ? 'Applications'
            : tab == 4
                ? 'Earnings'
                : employerMode && canManage
                    ? 'Employer dashboard'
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
                    onPressed: () => ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(
                            content: Text('You are all caught up.'))),
                    icon: const Icon(Icons.notifications_none,
                        color: Color(0xFF64748B))),
                IconButton(
                    onPressed: () => setState(() => tab = 3),
                    icon: const Icon(Icons.account_circle_outlined,
                        color: primaryBlue))
              ]),
              if (tab == 1)
                Padding(
                    padding: const EdgeInsets.only(bottom: 12),
                    child: SegmentedButton<bool>(
                        segments: const [
                          ButtonSegment(value: false, label: Text('Worker')),
                          ButtonSegment(
                              value: true, label: Text('Employer dashboard'))
                        ],
                        selected: {
                          employerMode
                        },
                        onSelectionChanged: (v) =>
                            setState(() => employerMode = v.first))),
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
                  Expanded(child: _metric('Earnings', balance)),
                  const SizedBox(width: 6),
                  Expanded(
                      child: _metric(
                          'Active tasks',
                          '${ownAssignments.where((a) => [
                                'active',
                                'revision'
                              ].contains(a['status'])).length}')),
                  const SizedBox(width: 6),
                  Expanded(child: _metric('Accuracy', 'Not rated'))
                ]),
                _sectionTitle('Recommended opportunities'),
                if (openListings.isEmpty)
                  _emptyCard('No opportunities yet',
                      'New opportunities will show here when employers publish work.')
                else
                  ...openListings.map((item) => Card(
                      color: Colors.white,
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
                          subtitle: Text(item.company,
                              style: const TextStyle(fontSize: 11)),
                          trailing: Text(item.pay,
                              style: const TextStyle(
                                  fontSize: 11,
                                  color: primaryBlue,
                                  fontWeight: FontWeight.w600)),
                          onTap: () => _apply(item)))),
                _sectionTitle('Earnings overview'),
                _earningsChart(),
              ] else if (tab == 2 && !employerMode) ...[
                _sectionTitle('Active and recent tasks'),
                if (ownAssignments.isEmpty)
                  _emptyCard('Your assigned work will appear here.',
                      'Explore opportunities and apply to work that matches your skills.')
                else
                  ...ownAssignments.map((a) {
                    final item = findListing(a['listing']);
                    return _workCard(item?.title ?? 'Assignment #${a['id']}',
                        item?.company ?? 'Organization', a['status'] as String);
                  }),
              ] else if (tab == 3 && !employerMode) ...[
                _sectionTitle('Applications'),
                if (ownApplications.isEmpty)
                  _emptyCard('No applications yet',
                      'Your submitted applications and their status will appear here.')
                else
                  ...ownApplications.map((a) {
                    final item = findListing(a['listing']);
                    return _workCard(
                        item?.title ?? 'Opportunity #${a['listing']}',
                        item?.company ?? 'Organization',
                        a['status'] as String);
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
                if (!canManage)
                  Card(
                      color: const Color(0xFFEFF6FF),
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
                      'Workforce',
                      'Finance',
                      'Messages'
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
                                        setState(() => employerSection = name);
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
                          color: Colors.white,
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
                                            color: Colors.blueGrey.shade600,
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
                  ...managedListings
                      .map((l) => _workCard(l.title, l.company, l.status)),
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
                          color: Colors.white,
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
                      return Card(
                          color: Colors.white,
                          child: ListTile(
                              title:
                                  Text(item?.title ?? 'Assignment #${a['id']}'),
                              subtitle: Text('Worker #${a['worker']}'),
                              trailing: Wrap(children: [
                                IconButton(
                                    onPressed: () =>
                                        _review(a['id'] as int, 'approve'),
                                    icon: const Icon(Icons.check,
                                        color: Colors.green)),
                                IconButton(
                                    onPressed: () =>
                                        _review(a['id'] as int, 'revision'),
                                    icon: const Icon(Icons.replay,
                                        color: primaryBlue))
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
                        'Organization balance',
                        NumberFormat.currency(
                                locale: 'en_KE',
                                name: w['currency'] as String,
                                decimalDigits: 2)
                            .format((w['balance_minor'] as int) / 100))),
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
                  _emptyCard('Messaging is coming soon',
                      'Worker conversations will appear here when messaging is available.')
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
                      style:
                          const TextStyle(fontSize: 9, color: Colors.blueGrey)),
                ],
              ),
            ),
          );
        }),
      ),
    );
  }

  Widget _metric(String title, String value) => Card(
      color: Colors.white,
      child: Padding(
          padding: const EdgeInsets.all(15),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(title,
                style:
                    TextStyle(color: Colors.blueGrey.shade600, fontSize: 12)),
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
      color: Colors.white,
      child: Padding(
          padding: const EdgeInsets.all(16),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(title, style: const TextStyle(fontWeight: FontWeight.bold)),
            const SizedBox(height: 5),
            Text(body,
                style: TextStyle(color: Colors.blueGrey.shade600, height: 1.4))
          ])));
  Widget _workCard(String title, String subtitle, String status) => Card(
      color: Colors.white,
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
    final employerAccess = memberships.any((m) =>
        m['is_active'] == true && ['owner', 'manager'].contains(m['role']));
    const categoryData = <(String, IconData)>[
      ('AI & Data', Icons.psychology_outlined),
      ('Development', Icons.code_rounded),
      ('Design', Icons.palette_outlined),
      ('Writing', Icons.edit_note_rounded),
      ('Support', Icons.headphones_outlined),
      ('Marketing', Icons.bar_chart_rounded)
    ];
    return Scaffold(
      appBar: AppBar(
          titleSpacing: 16,
          title: tab == 0
              ? const Row(children: [
                  Icon(Icons.layers_outlined, color: primaryBlue, size: 19),
                  SizedBox(width: 7),
                  Text('WorkPlatform',
                      style: TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.w600,
                          letterSpacing: -.3))
                ])
              : Text(
                  employerMode && employerAccess
                      ? 'Employer · $employerSection'
                      : 'Worker dashboard',
                  style: const TextStyle(
                      fontSize: 16, fontWeight: FontWeight.w600)),
          actions: [
            if (tab == 0)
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
                      setState(() => tab = 1);
                      _loadWorkspace();
                    } else {
                      setState(() => tab = 0);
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
                SliverToBoxAdapter(
                    child: Container(
                        margin: const EdgeInsets.fromLTRB(12, 10, 12, 12),
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                            color: const Color(0xFFEFF6FF),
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
                                      color: Colors.blueGrey.shade700,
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
                                          setState(() {
                                            tab = 1;
                                            employerMode = true;
                                          });
                                          _loadWorkspace();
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
                                    color: Colors.white,
                                    borderRadius: BorderRadius.circular(8),
                                    child: InkWell(
                                        borderRadius: BorderRadius.circular(8),
                                        onTap: () {
                                          setState(() => search = item.$1);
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
                                  onChanged: (value) =>
                                      setState(() => search = value),
                                  decoration: InputDecoration(
                                      hintText: 'Role, skill, or company',
                                      prefixIcon: const Icon(Icons.search),
                                      filled: true,
                                      fillColor: Colors.white,
                                      border: OutlineInputBorder(
                                          borderRadius:
                                              BorderRadius.circular(10),
                                          borderSide: BorderSide(
                                              color: Colors.grey.shade200)),
                                      enabledBorder: OutlineInputBorder(
                                          borderRadius:
                                              BorderRadius.circular(10),
                                          borderSide: BorderSide(
                                              color: Colors.grey.shade200)))),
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
                                    color: Colors.white,
                                    elevation: 0,
                                    shape: RoundedRectangleBorder(
                                        borderRadius: BorderRadius.circular(12),
                                        side: BorderSide(
                                            color: Colors.grey.shade200)),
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
                                                      color:
                                                          Colors.grey.shade700,
                                                      height: 1.4,
                                                      fontSize: 12)),
                                              const SizedBox(height: 13),
                                              Row(children: [
                                                Icon(Icons.public,
                                                    size: 15,
                                                    color:
                                                        Colors.grey.shade600),
                                                const SizedBox(width: 5),
                                                Text(item.mode,
                                                    style: TextStyle(
                                                        color: Colors
                                                            .grey.shade700,
                                                        fontSize: 11)),
                                                const Spacer(),
                                                Text(item.pay,
                                                    style: const TextStyle(
                                                        fontWeight:
                                                            FontWeight.bold,
                                                        color: primaryBlue))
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
              selectedIndex: tab - 1,
              onDestinationSelected: (value) {
                if (employerMode && employerAccess) {
                  const sections = [
                    'Overview',
                    'Projects',
                    'Applications',
                    'Finance'
                  ];
                  setState(() {
                    tab = 1;
                    employerSection = sections[value];
                  });
                } else {
                  setState(() => tab = value + 1);
                }
                _loadWorkspace();
              },
              destinations: employerMode && employerAccess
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
                          icon: Icon(Icons.account_balance_wallet_outlined),
                          label: 'Finance')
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
                          label: 'Earnings')
                    ]),
    );
  }
}
