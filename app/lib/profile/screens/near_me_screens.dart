// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:latlong2/latlong.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../app/theme.dart';
import '../../platform/voice/voice.dart';
import '../app.dart';
import '../location.dart';
import '../state.dart';
import '../ui.dart';
import 'mentor_screens.dart';
import 'mission_screens.dart';

/// Pin filters, as big buttons a first-time phone user can read.
enum NearFilter { institutes, mentors, work, missions }

const _kindColour = {'institute': K.blue, 'mentor': K.green, 'opening': K.saffron, 'mission': K.peachInk};
const _kindIcon = {
  'institute': Icons.school,
  'mentor': Icons.person,
  'opening': Icons.work,
  'mission': Icons.handyman,
};

/// Near me: institutes that fit the student's paths, mentors and work around them, on a map with a
/// plain list below it.
///
/// Fast on a slow phone: it opens at once with the last saved map (or the student's district, never
/// waiting for GPS), fetches one light request, and moves to the exact position when the device gives
/// it. Filters switch on the phone without asking the server again.
class NearMeScreen extends StatefulWidget {
  const NearMeScreen({super.key, this.locator, this.showTiles = true, this.career});

  /// Tests pass a fake; null uses the device.
  final Locator? locator;

  /// Map tiles come from OpenStreetMap; tests turn them off.
  final bool showTiles;

  /// Show only what fits this path (from a Plan my path card).
  final String? career;

  @override
  State<NearMeScreen> createState() => _NearMeScreenState();
}

class _NearMeScreenState extends State<NearMeScreen> {
  final _map = MapController();
  late final Locator _locator = widget.locator ?? Locator();
  final _speaker = Speaker();
  final Set<NearFilter> _filters = {...NearFilter.values};
  bool _fitsOnly = false;
  NearMeData? _data;
  MapItemData? _selected;
  bool _loading = true;
  bool _locating = false;
  String? _error;
  bool _mapReady = false;

  bool _started = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started) return;
    _started = true;
    final app = context.profileState;
    _data = widget.career == null ? app.nearMe : null; // the last map shows at once
    _load();
    if (app.locationAllowed) _useLocation();
  }

  @override
  void dispose() {
    _speaker.stop();
    super.dispose();
  }

  Future<void> _load({Spot? at}) async {
    final app = context.profileState;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await app.loadNearMe(at: at ?? app.lastSpot, career: widget.career);
      if (!mounted) return;
      setState(() => _data = data);
      _moveTo(data.centre.lat, data.centre.lon, at != null || app.lastSpot != null ? 12 : 10);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _useLocation() async {
    final app = context.profileState;
    setState(() => _locating = true);
    final spot = await _locator.locate();
    if (!mounted) return;
    setState(() => _locating = false);
    if (spot == null) {
      await app.setLocationAllowed(false);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            key: const Key('no-location'),
            content: Text(
              app.l(
                'Location is off, so the map shows your district.',
                'लोकेशन बंद है, इसलिए नक्शा आपका ज़िला दिखा रहा है।',
                'लोकेशन बंद आहे, म्हणून नकाशा तुमचा जिल्हा दाखवत आहे.',
              ),
            ),
          ),
        );
      }
      return;
    }
    await app.setLocationAllowed(true, spot: spot);
    await _load(at: spot);
  }

  void _moveTo(double lat, double lon, double zoom) {
    if (_mapReady) _map.move(LatLng(lat, lon), zoom);
  }

  void _zoom(double by) {
    if (!_mapReady) return;
    final camera = _map.camera;
    _map.move(camera.center, (camera.zoom + by).clamp(5, 17));
  }

  List<MapItemData> get _visible {
    final items = _data?.items ?? const <MapItemData>[];
    return items.where((i) {
      final filter = switch (i.kind) {
        'institute' => NearFilter.institutes,
        'mentor' => NearFilter.mentors,
        'mission' => NearFilter.missions,
        _ => NearFilter.work,
      };
      return _filters.contains(filter) && (!_fitsOnly || i.fits);
    }).toList();
  }

  void _select(MapItemData item) {
    setState(() => _selected = item);
    _moveTo(item.lat, item.lon, _mapReady ? _map.camera.zoom.clamp(11, 15) : 12);
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final data = _data;
    final visible = _visible;
    final counts = data?.counts;
    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            ScreenHeader(
              en: 'Near me',
              hi: 'मेरे पास',
              mr: 'माझ्या जवळ',
              trailing: _loading || _locating
                  ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5))
                  : null,
              below: Text(
                data == null
                    ? app.l('Finding places near you…', 'आपके पास की जगहें ढूँढ रहे हैं…', 'तुमच्या जवळची ठिकाणे शोधत आहोत…')
                    : '${data.centre.source == 'location' ? app.l('Near you', 'आपके पास', 'तुमच्या जवळ') : data.centre.label}'
                        ' · ${app.l('within', 'के अंदर', 'च्या आत')} ${data.radiusKm.toStringAsFixed(0)} km',
                key: const Key('near-centre'),
                style: K.small,
              ),
            ),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  _FilterButton(
                    key: const Key('filter-institutes'),
                    icon: Icons.school,
                    colour: K.blue,
                    label: app.l('Colleges & ITIs', 'कॉलेज और ITI', 'कॉलेज व ITI'),
                    count: counts?.institutes,
                    on: _filters.contains(NearFilter.institutes),
                    onTap: () => setState(() => _toggle(NearFilter.institutes)),
                  ),
                  _FilterButton(
                    key: const Key('filter-mentors'),
                    icon: Icons.person,
                    colour: K.green,
                    label: app.l('Mentors', 'मेंटर', 'मार्गदर्शक'),
                    count: counts?.mentors,
                    on: _filters.contains(NearFilter.mentors),
                    onTap: () => setState(() => _toggle(NearFilter.mentors)),
                  ),
                  _FilterButton(
                    key: const Key('filter-work'),
                    icon: Icons.work,
                    colour: K.saffron,
                    label: app.l('Work', 'काम', 'काम'),
                    count: counts?.work,
                    on: _filters.contains(NearFilter.work),
                    onTap: () => setState(() => _toggle(NearFilter.work)),
                  ),
                  _FilterButton(
                    key: const Key('filter-missions'),
                    icon: Icons.handyman,
                    colour: K.peachInk,
                    label: app.l('Gaon Missions', 'गाँव के काम', 'गावातील कामे'),
                    count: counts?.missions,
                    on: _filters.contains(NearFilter.missions),
                    onTap: () => setState(() => _toggle(NearFilter.missions)),
                  ),
                  FilterChip(
                    key: const Key('fits-only'),
                    label: Text(app.l('Fits my path', 'मेरे रास्ते के लिए', 'माझ्या मार्गासाठी')),
                    selected: _fitsOnly,
                    onSelected: (v) => setState(() => _fitsOnly = v),
                  ),
                ],
              ),
            ),
            if (!app.locationAllowed && !_locating)
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
                child: Material(
                  color: K.blueTint,
                  borderRadius: BorderRadius.circular(16),
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(14, 6, 6, 6),
                    child: Row(
                      children: [
                        const Icon(Icons.my_location, color: K.blue),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            app.l(
                              'Show places near where you are now?',
                              'अभी जहाँ हैं, उसके पास की जगहें दिखाएँ?',
                              'आत्ता जिथे आहात, त्याजवळची ठिकाणे दाखवू?',
                            ),
                            style: K.body,
                          ),
                        ),
                        TextButton(
                          key: const Key('use-location'),
                          onPressed: _useLocation,
                          child: Text(app.l('Yes', 'हाँ', 'हो')),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.all(12),
                child: Text(_error!, key: const Key('near-error'), style: const TextStyle(color: K.red)),
              ),
            Expanded(
              flex: 6,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 10, 16, 8),
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(20),
                  child: Stack(
                    children: [
                      FlutterMap(
                        mapController: _map,
                        options: MapOptions(
                          initialCenter: LatLng(data?.centre.lat ?? 18.52, data?.centre.lon ?? 73.86),
                          initialZoom: data?.centre.source == 'location' ? 12 : 10,
                          minZoom: 5,
                          maxZoom: 17,
                          backgroundColor: K.track,
                          onMapReady: () => _mapReady = true,
                          onTap: (_, _) => setState(() => _selected = null),
                        ),
                        children: [
                          if (widget.showTiles)
                            TileLayer(
                              urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
                              userAgentPackageName: 'in.kaabil.app',
                              keepBuffer: 4,
                              panBuffer: 1,
                            ),
                          if (data?.centre.source == 'location')
                            MarkerLayer(
                              markers: [
                                Marker(
                                  point: LatLng(data!.centre.lat, data.centre.lon),
                                  width: 26,
                                  height: 26,
                                  child: Container(
                                    key: const Key('you-are-here'),
                                    decoration: BoxDecoration(
                                      color: K.blue,
                                      shape: BoxShape.circle,
                                      border: Border.all(color: K.surface, width: 4),
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          if (_selected?.radiusM != null)
                            CircleLayer(
                              circles: [
                                CircleMarker(
                                  key: const Key('proof-area'),
                                  point: LatLng(_selected!.lat, _selected!.lon),
                                  radius: _selected!.radiusM!.toDouble(),
                                  useRadiusInMeter: true,
                                  color: const Color(0x337A4106),
                                  borderColor: K.peachInk,
                                  borderStrokeWidth: 2,
                                ),
                              ],
                            ),
                          MarkerLayer(
                            markers: [
                              for (final item in visible)
                                Marker(
                                  point: LatLng(item.lat, item.lon),
                                  width: 44,
                                  height: 44,
                                  child: _Pin(item: item, selected: _selected?.id == item.id, onTap: () => _select(item)),
                                ),
                            ],
                          ),
                          if (widget.showTiles)
                            const RichAttributionWidget(
                              attributions: [TextSourceAttribution('OpenStreetMap contributors')],
                            ),
                        ],
                      ),
                      Positioned(
                        right: 10,
                        top: 10,
                        child: Column(
                          children: [
                            RoundButton(key: const Key('zoom-in'), icon: Icons.add, tooltip: '+', onPressed: () => _zoom(1)),
                            const SizedBox(height: 8),
                            RoundButton(key: const Key('zoom-out'), icon: Icons.remove, tooltip: '−', onPressed: () => _zoom(-1)),
                            const SizedBox(height: 8),
                            RoundButton(
                              key: const Key('back-to-area'),
                              icon: Icons.center_focus_strong,
                              tooltip: app.l('Back to my area', 'मेरे इलाके पर', 'माझ्या भागावर'),
                              onPressed: data == null ? null : () => _moveTo(data.centre.lat, data.centre.lon, 11),
                            ),
                          ],
                        ),
                      ),
                      if (_selected != null)
                        Positioned(
                          left: 10,
                          right: 10,
                          bottom: 10,
                          child: _PinCard(item: _selected!, speaker: _speaker),
                        ),
                    ],
                  ),
                ),
              ),
            ),
            Expanded(
              flex: 5,
              child: visible.isEmpty && !_loading
                  ? Center(
                      child: Padding(
                        padding: const EdgeInsets.all(20),
                        child: Text(
                          app.l(
                            'Nothing here yet. Try another filter.',
                            'यहाँ अभी कुछ नहीं। दूसरा फ़िल्टर चुनिए।',
                            'इथे अजून काही नाही. दुसरा फिल्टर निवडा.',
                          ),
                          style: K.small,
                        ),
                      ),
                    )
                  : ListView.separated(
                      key: const Key('near-list'),
                      padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                      itemCount: visible.length,
                      separatorBuilder: (_, _) => const SizedBox(height: 8),
                      itemBuilder: (_, i) => _Row(item: visible[i], onTap: () => _select(visible[i])),
                    ),
            ),
          ],
        ),
      ),
    );
  }

  void _toggle(NearFilter f) => _filters.contains(f) ? _filters.remove(f) : _filters.add(f);
}

class _FilterButton extends StatelessWidget {
  const _FilterButton({
    super.key,
    required this.icon,
    required this.colour,
    required this.label,
    required this.count,
    required this.on,
    required this.onTap,
  });

  final IconData icon;
  final Color colour;
  final String label;
  final int? count;
  final bool on;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Material(
    color: on ? colour : K.surface,
    shape: StadiumBorder(side: BorderSide(color: colour, width: 2)),
    child: InkWell(
      customBorder: const StadiumBorder(),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 20, color: on ? K.surface : colour),
            const SizedBox(width: 6),
            Text(
              count == null ? label : '$label  $count',
              style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: on ? K.surface : colour),
            ),
          ],
        ),
      ),
    ),
  );
}

class _Pin extends StatelessWidget {
  const _Pin({required this.item, required this.selected, required this.onTap});

  final MapItemData item;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => GestureDetector(
    key: Key('pin-${item.id}'),
    onTap: onTap,
    child: Container(
      decoration: BoxDecoration(
        color: _kindColour[item.kind] ?? K.grey,
        shape: BoxShape.circle,
        border: Border.all(color: item.fits ? K.surface : K.nightLine, width: selected ? 5 : (item.fits ? 3 : 1.5)),
        boxShadow: const [BoxShadow(color: Color(0x33000000), blurRadius: 4, offset: Offset(0, 2))],
      ),
      child: Icon(_kindIcon[item.kind] ?? Icons.place, color: K.surface, size: selected ? 24 : 20),
    ),
  );
}

String _about(ProfileState app, double km) =>
    km < 1 ? app.l('under 1 km', '1 km से कम', '1 km पेक्षा कमी') : '${app.l('about', 'लगभग', 'सुमारे')} ${km.toStringAsFixed(km < 10 ? 1 : 0)} km';

class _Row extends StatelessWidget {
  const _Row({required this.item, required this.onTap});

  final MapItemData item;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final colour = _kindColour[item.kind] ?? K.grey;
    return Material(
      key: Key('row-${item.id}'),
      color: K.surface,
      borderRadius: BorderRadius.circular(16),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            children: [
              CircleAvatar(
                backgroundColor: colour,
                child: Icon(_kindIcon[item.kind] ?? Icons.place, color: K.surface),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(item.title, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                    if (item.subtitle.isNotEmpty) Text(item.subtitle, style: K.small, maxLines: 1, overflow: TextOverflow.ellipsis),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(_about(app, item.distanceKm), style: K.small),
                  if (item.fits) Tag(app.l('Fits your path', 'आपके रास्ते का', 'तुमच्या मार्गाचे'), blue: true),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// The card shown when a pin is tapped: plain words and up to three big actions.
class _PinCard extends StatelessWidget {
  const _PinCard({required this.item, required this.speaker});

  final MapItemData item;
  final Speaker speaker;

  Future<void> _directions() async {
    final url = Uri.parse('https://www.google.com/maps/dir/?api=1&destination=${item.lat},${item.lon}');
    await launchUrl(url, mode: LaunchMode.externalApplication);
  }

  void _details(BuildContext context) {
    final screen = switch (item.kind) {
      'institute' => PlaceScreen(placeId: item.id),
      'mentor' => MentorScreen(mentorId: item.id),
      'mission' => const MissionsScreen(),
      _ => null,
    };
    if (screen != null) Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => screen));
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final what = switch (item.kind) {
      'institute' => app.l('Place to study', 'पढ़ने की जगह', 'शिकण्याचे ठिकाण'),
      'mentor' => app.l('Mentor', 'मेंटर', 'मार्गदर्शक'),
      'mission' => app.l('Gaon Mission', 'गाँव का काम', 'गावातील काम'),
      _ => app.l('Work', 'काम', 'काम'),
    };
    final spoken = '${item.title}. ${item.subtitle}. ${_about(app, item.distanceKm)}.';
    return Material(
      key: const Key('pin-card'),
      color: K.surface,
      elevation: 6,
      borderRadius: BorderRadius.circular(20),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisSize: MainAxisSize.min,
          children: [
            Row(
              children: [
                Expanded(child: Text(item.title, style: K.display(18, height: 1.2))),
                IconButton(
                  key: const Key('speak-pin'),
                  tooltip: app.l('Read aloud', 'सुनाओ', 'वाचून दाखवा'),
                  icon: const Icon(Icons.volume_up),
                  onPressed: () => speaker.say(spoken, lang: app.lang),
                ),
              ],
            ),
            Text('$what · ${_about(app, item.distanceKm)}${item.approximate ? ' · ${app.l('area', 'इलाका', 'भाग')}' : ''}', style: K.small),
            if (item.subtitle.isNotEmpty) Text(item.subtitle, style: K.body),
            if (item.radiusM != null)
              Text(
                app.l(
                  'Take the proof photo within ${item.radiusM} m of this spot.',
                  'सबूत की फ़ोटो इस जगह के ${item.radiusM} मीटर के अंदर लें।',
                  'पुराव्याचा फोटो या जागेच्या ${item.radiusM} मीटरच्या आत घ्या.',
                ),
                key: const Key('proof-radius'),
                style: K.small,
              ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: FilledButton.icon(
                    key: const Key('directions'),
                    icon: const Icon(Icons.directions),
                    label: Text(app.l('Directions', 'रास्ता', 'रस्ता')),
                    onPressed: _directions,
                  ),
                ),
                if (item.kind != 'opening') ...[
                  const SizedBox(width: 10),
                  Expanded(
                    child: OutlinedButton.icon(
                      key: const Key('details'),
                      icon: const Icon(Icons.info_outline),
                      label: Text(app.l('Details', 'जानकारी', 'माहिती')),
                      onPressed: () => _details(context),
                    ),
                  ),
                ],
              ],
            ),
          ],
        ),
      ),
    );
  }
}

/// One institute: courses, the paths it leads to with net cost and payback, and where it comes from.
class PlaceScreen extends StatefulWidget {
  const PlaceScreen({super.key, required this.placeId});

  final String placeId;

  @override
  State<PlaceScreen> createState() => _PlaceScreenState();
}

class _PlaceScreenState extends State<PlaceScreen> {
  late final Future<PlaceData> _place = context.profileState.api.place(widget.placeId, lang: context.profileState.lang);

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Scaffold(
      body: SafeArea(
        child: FutureBuilder<PlaceData>(
          future: _place,
          builder: (context, snap) {
            final p = snap.data;
            if (snap.hasError) return Center(child: Text('${snap.error}'));
            if (p == null) return const Center(child: CircularProgressIndicator());
            return ListView(
              padding: const EdgeInsets.only(bottom: 24),
              children: [
                ScreenHeader(en: p.name, hi: p.name, mr: p.name, below: Text('${p.kind.toUpperCase()} · ${p.taluka ?? p.district}, ${p.district}', style: K.small)),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      FilledButton.icon(
                        key: const Key('place-directions'),
                        icon: const Icon(Icons.directions),
                        label: Text(app.l('Directions', 'रास्ता', 'रस्ता')),
                        onPressed: () => launchUrl(Uri.parse(p.directionsUrl), mode: LaunchMode.externalApplication),
                      ),
                      const SizedBox(height: 16),
                      Bi('Courses', 'कोर्स', 'अभ्यासक्रम', style: K.display(18)),
                      const SizedBox(height: 6),
                      Wrap(spacing: 6, runSpacing: 6, children: [for (final c in p.courses) Tag(c)]),
                      const SizedBox(height: 16),
                      Bi('Paths it leads to', 'यहाँ से रास्ते', 'इथून मार्ग', style: K.display(18)),
                      const SizedBox(height: 6),
                      for (final c in p.careers)
                        Card(
                          key: Key('place-career-${c.careerId}'),
                          child: ListTile(
                            title: Text(c.title, style: const TextStyle(fontWeight: FontWeight.w700)),
                            subtitle: Text(
                              c.hasCost
                                  ? '${app.l('Net cost', 'कुल खर्च', 'निव्वळ खर्च')} ₹${c.netLow}–₹${c.netHigh}'
                                      '${c.paybackMonth != null ? ' · ${app.l('paid back in month', 'पैसा वापस: महीना', 'पैसे परत: महिना')} ${c.paybackMonth}' : ''}'
                                  : app.l('Cost data not added yet', 'खर्च की जानकारी अभी नहीं', 'खर्चाची माहिती अजून नाही'),
                            ),
                            trailing: c.inMyPlan ? Tag(app.l('In your plan', 'आपकी योजना में', 'तुमच्या योजनेत'), blue: true) : null,
                          ),
                        ),
                      const SizedBox(height: 12),
                      Text(
                        '${p.approximate ? app.l('Location is approximate. ', 'जगह अनुमानित है। ', 'ठिकाण अंदाजे आहे. ') : ''}${p.source}',
                        key: const Key('place-source'),
                        style: K.tiny,
                      ),
                    ],
                  ),
                ),
              ],
            );
          },
        ),
      ),
    );
  }
}
