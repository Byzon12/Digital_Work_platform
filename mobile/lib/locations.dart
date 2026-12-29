import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:url_launcher/url_launcher.dart';

typedef Json = Map<String, dynamic>;
typedef Request = Future<dynamic> Function(String, String, Json);
typedef Locate = Future<Map<String, double>> Function();

List<LatLng> decodeRoute(String line) {
  int i = 0, lat = 0, lng = 0;
  int next() {
    int n = 0, shift = 0, b;
    do {
      b = line.codeUnitAt(i++) - 63;
      n |= (b & 31) << shift;
      shift += 5;
    } while (b >= 32);
    return n.isOdd ? ~(n >> 1) : n >> 1;
  }

  final path = <LatLng>[];
  while (i < line.length) {
    lat += next();
    lng += next();
    path.add(LatLng(lat / 1e5, lng / 1e5));
  }
  return path;
}

class WorksiteMap extends StatelessWidget {
  final Json point;
  final String line;
  final ValueChanged<LatLng>? move;
  const WorksiteMap(this.point, {super.key, this.move, this.line = ''});
  @override
  Widget build(BuildContext context) {
    final pin = LatLng(point['latitude'], point['longitude']);
    if (!const bool.fromEnvironment('DWP_MAPS_ENABLED')) {
      return TextButton(
          onPressed: () => launchUrl(
              Uri.https('www.google.com', '/maps/search/',
                  {'api': '1', 'query': '${pin.latitude},${pin.longitude}'}),
              mode: LaunchMode.externalApplication),
          child: Text('Open in Google Maps ${pin.latitude}, ${pin.longitude}'));
    }
    final path = decodeRoute(line);
    return SizedBox(
        height: 230,
        child: GoogleMap(
            key: ValueKey((pin, line)),
            initialCameraPosition: CameraPosition(target: pin, zoom: 16),
            markers: {
              Marker(
                  markerId: const MarkerId('site'),
                  position: pin,
                  draggable: move != null,
                  onDragEnd: move),
              if (path.isNotEmpty)
                Marker(
                    markerId: const MarkerId('origin'),
                    position: path.first,
                    icon: BitmapDescriptor.defaultMarkerWithHue(
                        BitmapDescriptor.hueBlue))
            },
            polylines: {
              if (path.isNotEmpty)
                Polyline(
                    polylineId: const PolylineId('route'),
                    points: path,
                    width: 6,
                    color: Colors.blue)
            },
            onMapCreated: (controller) {
              if (path.length < 2) return;
              final lat = path.map((p) => p.latitude).toList()..sort();
              final lon = path.map((p) => p.longitude).toList()..sort();
              controller.moveCamera(CameraUpdate.newLatLngBounds(
                  LatLngBounds(
                      southwest: LatLng(lat.first, lon.first),
                      northeast: LatLng(lat.last, lon.last)),
                  40));
            }));
  }
}

class SitePicker extends StatefulWidget {
  final Locate locate;
  final Request request;
  const SitePicker(this.locate, this.request, {super.key});
  @override
  State<SitePicker> createState() => _Picker();
}

class _Picker extends State<SitePicker> {
  Json? site;
  String query = '', message = '';
  List places = [];
  bool busy = false;
  @override
  void initState() {
    super.initState();
    find(true);
  }

  Future<void> find(bool gps) async {
    setState(() {
      busy = true;
      message = '';
      places = [];
    });
    try {
      if (gps) {
        final p = await widget.locate();
        site = {'latitude': p['latitude'], 'longitude': p['longitude']};
      } else {
        final data = await widget
            .request('/locations/search/', 'POST', {'query': query});
        places = data['places'];
        if (places.isEmpty) message = 'No matching addresses';
      }
    } catch (e) {
      message = e.toString();
    }
    if (mounted) setState(() => busy = false);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
      appBar: AppBar(title: const Text('Confirm worksite')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        TextField(
            onChanged: (v) => query = v,
            decoration:
                const InputDecoration(labelText: 'Address or building')),
        Wrap(children: [
          TextButton(
              onPressed: busy ? null : () => find(false),
              child: const Text('Search Google Maps')),
          TextButton(
              onPressed: busy ? null : () => find(true),
              child: const Text('Use current location'))
        ]),
        if (busy) const LinearProgressIndicator(),
        if (message.isNotEmpty) Text(message),
        for (final p in places)
          ListTile(
              title: Text(p['formattedAddress']),
              onTap: () => setState(() {
                    site = {
                      ...p['location'],
                      'address': p['formattedAddress'],
                      'building': p['displayName']['text']
                    };
                    places = [];
                  })),
        if (site != null) ...[
          WorksiteMap(site!,
              move: (pin) => setState(() => site = {
                    'latitude': pin.latitude,
                    'longitude': pin.longitude
                  })),
          TextButton(
              onPressed: busy
                  ? null
                  : () async {
                      final current = site!;
                      setState(() => busy = true);
                      try {
                        final data = await widget.request(
                            '/locations/reverse/', 'POST', current);
                        if (identical(site, current) && data['address'] != '') {
                          site = {...current, 'address': data['address']};
                        } else {
                          message = 'No address found. Enter it manually.';
                        }
                      } catch (e) {
                        message = e.toString();
                      }
                      if (mounted) setState(() => busy = false);
                    },
              child: const Text('Look up pin address')),
          for (final k in ['location', 'address', 'building', 'instructions'])
            TextFormField(
                key: ValueKey((site, k)),
                initialValue: site![k],
                decoration: InputDecoration(
                    labelText: k == 'location' ? 'Public area only' : k),
                onChanged: (v) => site![k] = v),
        ]
      ]),
      bottomNavigationBar: SafeArea(
          child: FilledButton(
              onPressed: busy || site == null
                  ? null
                  : () => Navigator.pop(context, site),
              child: const Text('Confirm actual worksite'))));
}

class Directions extends StatefulWidget {
  final Json job;
  final Locate locate;
  final Request request;
  final Future<void> Function() reload;
  const Directions(this.job, this.locate, this.request, this.reload,
      {super.key});
  @override
  State<Directions> createState() => _Directions();
}

class _Directions extends State<Directions> {
  static const modes = {
    'DRIVE': 'driving',
    'WALK': 'walking',
    'BICYCLE': 'bicycling',
    'TWO_WHEELER': 'two-wheeler',
    'TRANSIT': 'transit'
  };
  Json routes = {};
  String mode = '', message = '';
  bool busy = false;
  Future<void> run(String action) async {
    setState(() {
      busy = true;
      message = '';
    });
    try {
      final id = widget.job['id'];
      if (action == 'route') {
        routes = {};
        mode = '';
        final point = await widget.locate();
        final found = <String, dynamic>{};
        await Future.wait(modes.keys.map((m) async {
          try {
            found[m] = await widget.request('/locations/route/', 'POST',
                {...point, 'assignment': id, 'mode': m});
          } catch (_) {/* Unsupported transport is omitted. */}
        }));
        routes = found;
        if (routes.isEmpty) {
          message = 'No routes available. Open Google Maps for directions.';
        } else {
          mode = modes.keys.firstWhere(routes.containsKey);
        }
      } else {
        await widget.request('/assignments/${id}/attendance/', 'POST', {
          'action': action,
          if (action == 'arrive') ...await widget.locate()
        });
        if (mounted) await widget.reload();
      }
    } catch (e) {
      message = e.toString();
    }
    if (mounted) setState(() => busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final Json site = widget.job['terms_snapshot'];
    final state = widget.job['travel_state'];
    final address = [site['building'], site['address']]
        .whereType<String>()
        .where((v) => v.isNotEmpty)
        .join(', ');
    final dest = '${site["latitude"]},${site["longitude"]}';
    final route = routes[mode];
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text('$address ${site["instructions"] ?? ""}'),
      WorksiteMap(site, line: route?['polyline']?['encodedPolyline'] ?? ''),
      if (busy) const LinearProgressIndicator(),
      if (message.isNotEmpty) Text(message),
      Wrap(children: [
        for (final m in modes.keys)
          if (routes[m] != null)
            ChoiceChip(
                label: Text(modes[m]!),
                selected: m == mode,
                onSelected: (_) => setState(() => mode = m)),
        if (route != null)
          Text(
              '${route["distanceMeters"]} m / ${(double.parse(route["duration"].replaceAll("s", "")) / 60).ceil()} min ${route["warnings"]?.join(" ") ?? ""}'),
        TextButton(
            onPressed: busy ? null : () => run('route'),
            child: Text(route == null
                ? 'Get Directions'
                : 'Refresh location / recalculate route')),
        TextButton(
            onPressed: () => Clipboard.setData(
                ClipboardData(text: address.isEmpty ? dest : address)),
            child: const Text('Copy Worksite Address')),
        FilledButton(
            onPressed: () async {
              final uri = Uri.https('www.google.com', '/maps/dir/', {
                'api': '1',
                'destination': dest,
                'dir_action': 'navigate',
                if (modes.containsKey(mode)) 'travelmode': modes[mode]!
              });
              if (!await launchUrl(uri, mode: LaunchMode.externalApplication) &&
                  mounted)
                setState(() => message = 'Unable to open Google Maps');
            },
            child: const Text('Start Navigation')),
        if (state == 'assigned')
          TextButton(
              onPressed: busy ? null : () => run('travel'),
              child: const Text('En Route')),
        if (['assigned', 'en_route'].contains(state))
          TextButton(
              onPressed: busy ? null : () => run('arrive'),
              child: const Text('Confirm Arrival')),
        if (state != null) Text(state.toString().replaceAll('_', ' '))
      ])
    ]);
  }
}
