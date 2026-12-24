import 'dart:convert';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';
import 'package:intl/intl.dart';

const apiBase = String.fromEnvironment('DWP_API_URL', defaultValue: 'http://10.0.2.2:8000/api/v1');
const forest = Color(0xFF255B45);

void main() => runApp(const DigitalWorkPlatformApp());

class DigitalWorkPlatformApp extends StatelessWidget {
  const DigitalWorkPlatformApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'Digital Work Platform', debugShowCheckedModeBanner: false,
    theme: ThemeData(colorScheme: ColorScheme.fromSeed(seedColor: forest), scaffoldBackgroundColor: const Color(0xFFF7F8F6), useMaterial3: true, fontFamily: 'Roboto'),
    home: const MarketplaceScreen(),
  );
}

class Listing {
  const Listing({required this.id, required this.title, required this.company, required this.description, required this.currency, required this.compensation, required this.mode, required this.access});
  final int id; final String title; final String company; final String description; final String currency; final int compensation; final String mode; final String access;
  factory Listing.fromJson(Map<String, dynamic> json) => Listing(id: json['id'] as int, title: json['title'] as String, company: json['organization_name'] as String? ?? 'Organization', description: json['description'] as String, currency: json['currency'] as String, compensation: json['compensation_minor'] as int, mode: json['work_mode'] as String, access: json['access_mode'] as String);
  String get pay { const zeroDigits = {'BIF', 'CLP', 'DJF', 'GNF', 'ISK', 'JPY', 'KMF', 'KRW', 'PYG', 'RWF', 'UGX', 'VND', 'VUV', 'XAF', 'XOF', 'XPF'}; const threeDigits = {'BHD', 'IQD', 'JOD', 'KWD', 'LYD', 'OMR', 'TND'}; final digits = zeroDigits.contains(currency) ? 0 : (threeDigits.contains(currency) ? 3 : 2); return NumberFormat.currency(locale: 'en_KE', name: currency, decimalDigits: digits).format(compensation / math.pow(10, digits)); }
}

class MarketplaceScreen extends StatefulWidget {
  const MarketplaceScreen({super.key});
  @override State<MarketplaceScreen> createState() => _MarketplaceScreenState();
}

class _MarketplaceScreenState extends State<MarketplaceScreen> {
  List<Listing> listings = []; bool loading = true; String? error; String? token; String search = '';
  @override void initState() { super.initState(); _load(); }
  Future<void> _load() async {
    try {
      final prefs = await SharedPreferences.getInstance(); token = prefs.getString('access');
      final response = await http.get(Uri.parse('$apiBase/listings/'));
      if (response.statusCode >= 400) throw Exception('Could not load opportunities.');
      final body = jsonDecode(response.body) as Map<String, dynamic>;
      setState(() { listings = (body['results'] as List).map((item) => Listing.fromJson(item as Map<String, dynamic>)).toList(); loading = false; });
    } catch (e) { if (mounted) setState(() { error = e.toString(); loading = false; }); }
  }
  Future<void> _login() async {
    final email = TextEditingController(); final password = TextEditingController();
    final credentials = await showDialog<List<String>>(context: context, builder: (context) => AlertDialog(
      title: const Text('Welcome back'), content: Column(mainAxisSize: MainAxisSize.min, children: [TextField(controller: email, decoration: const InputDecoration(labelText: 'Email or username')), TextField(controller: password, obscureText: true, decoration: const InputDecoration(labelText: 'Password'))]),
      actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')), FilledButton(onPressed: () => Navigator.pop(context, [email.text, password.text]), child: const Text('Sign in'))],
    ));
    if (credentials == null || !mounted) return;
    try {
      final response = await http.post(Uri.parse('$apiBase/auth/token/'), headers: {'Content-Type': 'application/json'}, body: jsonEncode({'username': credentials[0], 'password': credentials[1]}));
      if (response.statusCode >= 400) throw Exception('Check your sign-in details and try again.');
      final body = jsonDecode(response.body) as Map<String, dynamic>; token = body['access'] as String;
      final prefs = await SharedPreferences.getInstance(); await prefs.setString('access', token!);
      if (mounted) setState(() {});
    } catch (e) { if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString()))); }
  }
  Future<void> _apply(Listing item) async {
    if (item.access == 'managed') { ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('This opportunity is filled by employer assignment.'))); return; }
    if (token == null) { await _login(); return; }
    try {
      final response = await http.post(Uri.parse('$apiBase/applications/'), headers: {'Content-Type': 'application/json', 'Authorization': 'Bearer $token'}, body: jsonEncode({'listing': item.id, 'proposal': 'I am interested in this opportunity.'}));
      if (response.statusCode >= 400) throw Exception('Could not send application.');
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Application sent.')));
    } catch (e) { if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString()))); }
  }
  @override Widget build(BuildContext context) {
    final visible = listings.where((item) => '${item.title} ${item.company} ${item.description}'.toLowerCase().contains(search.toLowerCase())).toList();
    return Scaffold(
      appBar: AppBar(title: const Row(children: [Icon(Icons.auto_awesome_rounded, color: forest), SizedBox(width: 8), Text('DWP', style: TextStyle(fontWeight: FontWeight.w800, letterSpacing: -1))]), actions: [TextButton(onPressed: token == null ? _login : () async { final prefs = await SharedPreferences.getInstance(); await prefs.remove('access'); setState(() => token = null); }, child: Text(token == null ? 'Sign in' : 'Sign out')), const SizedBox(width: 8)]),
      body: RefreshIndicator(onRefresh: _load, child: CustomScrollView(slivers: [
        SliverToBoxAdapter(child: Padding(padding: const EdgeInsets.fromLTRB(20, 22, 20, 18), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('THE FUTURE OF WORK, OPENED UP', style: TextStyle(color: forest, fontSize: 10, letterSpacing: 1.2, fontWeight: FontWeight.bold)),
          const SizedBox(height: 12), const Text('Good work finds\ngood people.', style: TextStyle(fontSize: 34, height: 1.08, fontWeight: FontWeight.w700, letterSpacing: -1.5)),
          const SizedBox(height: 10), Text('Find meaningful opportunities and get paid for the work you do best.', style: TextStyle(color: Colors.grey.shade700, height: 1.5)),
          const SizedBox(height: 22), TextField(onChanged: (value) => setState(() => search = value), decoration: InputDecoration(hintText: 'Role, skill, or company', prefixIcon: const Icon(Icons.search), filled: true, fillColor: Colors.white, border: OutlineInputBorder(borderRadius: BorderRadius.circular(10), borderSide: BorderSide(color: Colors.grey.shade200)), enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(10), borderSide: BorderSide(color: Colors.grey.shade200)))),
          const SizedBox(height: 24), Text('${visible.length} opportunities to explore', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
        ]))),
        SliverToBoxAdapter(child: Padding(padding: const EdgeInsets.fromLTRB(18, 0, 18, 20), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('HOW DWP WORKS', style: TextStyle(color: forest, fontSize: 10, letterSpacing: 1, fontWeight: FontWeight.bold)),
          const SizedBox(height: 8),
          ClipRRect(borderRadius: BorderRadius.circular(10), child: Image.asset('assets/dwp-ecosystem.png', fit: BoxFit.fitWidth, width: double.infinity, semanticLabel: 'Employers post work, Digital Work Platform coordinates it, and workers complete tasks and earn.')),
        ]))),
        if (loading) const SliverFillRemaining(child: Center(child: CircularProgressIndicator()))
        else if (error != null) SliverFillRemaining(child: Center(child: Padding(padding: const EdgeInsets.all(24), child: Column(mainAxisSize: MainAxisSize.min, children: [const Icon(Icons.wifi_off, size: 35), const SizedBox(height: 12), Text(error!, textAlign: TextAlign.center), const SizedBox(height: 12), FilledButton(onPressed: _load, child: const Text('Try again'))]))))
        else if (visible.isEmpty) const SliverFillRemaining(child: Center(child: Text('No opportunities found yet.')))
        else SliverPadding(padding: const EdgeInsets.fromLTRB(18, 0, 18, 24), sliver: SliverList.builder(itemCount: visible.length, itemBuilder: (context, index) {
          final item = visible[index];
          return Padding(padding: const EdgeInsets.only(bottom: 12), child: Card(color: Colors.white, elevation: 0, shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12), side: BorderSide(color: Colors.grey.shade200)), child: Padding(padding: const EdgeInsets.all(16), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [CircleAvatar(backgroundColor: const Color(0xFFEAF0EA), foregroundColor: forest, child: Text(item.company.isNotEmpty ? item.company[0].toUpperCase() : 'W')), const SizedBox(width: 10), Expanded(child: Text(item.company, style: TextStyle(color: Colors.grey.shade700, fontSize: 12))), Icon(Icons.verified_rounded, size: 17, color: Colors.green.shade600)]),
            const SizedBox(height: 13), Text(item.title, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 17)), const SizedBox(height: 7), Text(item.description, maxLines: 3, overflow: TextOverflow.ellipsis, style: TextStyle(color: Colors.grey.shade700, height: 1.4, fontSize: 12)),
            const SizedBox(height: 13), Row(children: [Icon(Icons.public, size: 15, color: Colors.grey.shade600), const SizedBox(width: 5), Text(item.mode, style: TextStyle(color: Colors.grey.shade700, fontSize: 11)), const Spacer(), Text(item.pay, style: const TextStyle(fontWeight: FontWeight.bold, color: forest))]),
            const SizedBox(height: 13), SizedBox(width: double.infinity, child: OutlinedButton(onPressed: () => _apply(item), child: Text(item.access == 'managed' ? 'Managed assignment' : 'Apply for this work'))),
          ]))));
        }))
      ])),
    );
  }
}
