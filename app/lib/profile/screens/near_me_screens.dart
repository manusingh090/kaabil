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
const _kindIcon = {'institute': Icons.school, 'mentor': Icons.person, 'opening': Icons.work, 'mission': Icons.handyman};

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
  final _list = ScrollController();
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
    _list.dispose();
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
      setState(() {
        _data = data;
        if (_selected != null && !data.items.any((i) => i.id == _selected!.id)) _selected = null;
      });
      _fitAll();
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

  /// Show every visible pin (and the student's spot) at once; pins near the edges stay clear of the buttons.
  void _fitAll() {
    final data = _data;
    if (!_mapReady || data == null) return;
    final points = [LatLng(data.centre.lat, data.centre.lon), for (final i in _visible) LatLng(i.lat, i.lon)];
    if (points.length < 2) {
      _map.move(points.first, 12);
      return;
    }
    _map.fitCamera(
      CameraFit.coordinates(coordinates: points, padding: const EdgeInsets.fromLTRB(36, 36, 64, 36), maxZoom: 14),
    );
  }

  void _zoom(double by) {
    if (!_mapReady) return;
    final camera = _map.camera;
    _map.move(camera.center, (camera.zoom + by).clamp(5, 19));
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

  /// Select a place: its card shows above the list, and the map zooms in so pins that sat on top of
  /// each other come apart.
  void _select(MapItemData item) {
    setState(() => _selected = item);
    // A mission's proof area is only 20-30 m, so go close enough that its ring shows around the pin where the ring can be seen.
    final least = item.radiusM != null ? 18.0 : 14.0;
    _moveTo(item.lat, item.lon, _mapReady && _map.camera.zoom > least ? _map.camera.zoom : least);
    if (_list.hasClients) {
      _list.animateTo(0, duration: const Duration(milliseconds: 250), curve: Curves.easeOut);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final data = _data;
    final visible = _visible;
    final counts = data?.counts;
    final located = data?.centre.source == 'location';
    // The map keeps a steady size: about 40% of the screen, never covered by cards.
    final mapHeight = (MediaQuery.sizeOf(context).height * 0.4).clamp(220.0, 420.0);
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
                    ? app.l(
                        'Finding places near you…',
                        'आपके पास की जगहें ढूँढ रहे हैं…',
                        'तुमच्या जवळची ठिकाणे शोधत आहोत…',
                      )
                    : '${_centreLabel(app, data.centre)} · ${_within(app, data.radiusKm)}',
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
                    onTap: () => _toggle(NearFilter.institutes),
                  ),
                  _FilterButton(
                    key: const Key('filter-mentors'),
                    icon: Icons.person,
                    colour: K.green,
                    label: app.l('Mentors', 'मेंटर', 'मार्गदर्शक'),
                    count: counts?.mentors,
                    on: _filters.contains(NearFilter.mentors),
                    onTap: () => _toggle(NearFilter.mentors),
                  ),
                  _FilterButton(
                    key: const Key('filter-work'),
                    icon: Icons.work,
                    colour: K.saffron,
                    label: app.l('Work', 'काम', 'काम'),
                    count: counts?.work,
                    on: _filters.contains(NearFilter.work),
                    onTap: () => _toggle(NearFilter.work),
                  ),
                  _FilterButton(
                    key: const Key('filter-missions'),
                    icon: Icons.handyman,
                    colour: K.peachInk,
                    label: app.l('Gaon Missions', 'गाँव के काम', 'गावातील कामे'),
                    count: counts?.missions,
                    on: _filters.contains(NearFilter.missions),
                    onTap: () => _toggle(NearFilter.missions),
                  ),
                  FilterChip(
                    key: const Key('fits-only'),
                    avatar: const Icon(Icons.route, size: 18),
                    label: Text(app.l('Fits my path', 'मेरे रास्ते के लिए', 'माझ्या मार्गासाठी')),
                    selected: _fitsOnly,
                    onSelected: _setFitsOnly,
                  ),
                  ActionChip(
                    key: const Key('use-location'),
                    avatar: Icon(located ? Icons.my_location : Icons.location_searching, size: 18, color: K.blue),
                    label: Text(
                      located
                          ? app.l('Using my location', 'मेरी जगह से', 'माझ्या जागेवरून')
                          : app.l('Use my location', 'मेरी जगह दिखाओ', 'माझी जागा वापरा'),
                    ),
                    onPressed: _locating ? null : _useLocation,
                  ),
                ],
              ),
            ),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
                child: Text(
                  _error!,
                  key: const Key('near-error'),
                  style: const TextStyle(color: K.red),
                ),
              ),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 10, 16, 8),
              child: SizedBox(
                height: mapHeight,
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(20),
                  child: Stack(
                    children: [
                      FlutterMap(
                        mapController: _map,
                        options: MapOptions(
                          initialCenter: LatLng(data?.centre.lat ?? 18.52, data?.centre.lon ?? 73.86),
                          initialZoom: located ? 12 : 10,
                          minZoom: 5,
                          maxZoom: 19,
                          backgroundColor: K.track,
                          onMapReady: () {
                            _mapReady = true;
                            _fitAll();
                          },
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
                          if (_selected?.radiusM != null)
                            _ProofArea(
                              point: LatLng(_selected!.lat, _selected!.lon),
                              metres: _selected!.radiusM!.toDouble(),
                            ),
                          if (located)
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
                          MarkerLayer(
                            markers: [
                              // The selected pin is drawn last, so it sits on top of any pins beside it.
                              for (final item in [
                                ...visible.where((i) => i.id != _selected?.id),
                                ?_selectedIn(visible),
                              ])
                                Marker(
                                  point: LatLng(item.lat, item.lon),
                                  width: 44,
                                  height: 44,
                                  child: _Pin(
                                    item: item,
                                    selected: _selected?.id == item.id,
                                    onTap: () => _select(item),
                                  ),
                                ),
                            ],
                          ),
                          if (widget.showTiles)
                            const RichAttributionWidget(
                              alignment: AttributionAlignment.bottomLeft,
                              showFlutterMapAttribution: false,
                              attributions: [TextSourceAttribution('OpenStreetMap contributors')],
                            ),
                        ],
                      ),
                      Positioned(
                        right: 8,
                        top: 8,
                        child: Column(
                          children: [
                            _MapButton(
                              key: const Key('zoom-in'),
                              icon: Icons.add,
                              tooltip: app.l('Zoom in', 'पास से', 'जवळून'),
                              onPressed: () => _zoom(1),
                            ),
                            const SizedBox(height: 6),
                            _MapButton(
                              key: const Key('zoom-out'),
                              icon: Icons.remove,
                              tooltip: app.l('Zoom out', 'दूर से', 'दुरून'),
                              onPressed: () => _zoom(-1),
                            ),
                            const SizedBox(height: 6),
                            _MapButton(
                              key: const Key('back-to-area'),
                              icon: Icons.fit_screen,
                              tooltip: app.l('Show everything', 'सब दिखाओ', 'सर्व दाखवा'),
                              onPressed: data == null ? null : _fitAll,
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
            Expanded(
              child: visible.isEmpty && !_loading
                  ? Center(
                      child: Padding(
                        padding: const EdgeInsets.all(20),
                        child: Text(
                          _filters.isEmpty
                              ? app.l(
                                  'Turn on a button above to see places.',
                                  'जगहें देखने के लिए ऊपर कोई बटन चालू करें।',
                                  'ठिकाणे पाहण्यासाठी वरचे एखादे बटण चालू करा.',
                                )
                              : app.l(
                                  'Nothing here yet. Try another button above.',
                                  'यहाँ अभी कुछ नहीं। ऊपर दूसरा बटन चुनिए।',
                                  'इथे अजून काही नाही. वरचे दुसरे बटण निवडा.',
                                ),
                          key: const Key('near-empty'),
                          textAlign: TextAlign.center,
                          style: K.small,
                        ),
                      ),
                    )
                  : ListView(
                      key: const Key('near-list'),
                      controller: _list,
                      padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                      children: [
                        if (_selected != null) ...[
                          _PinCard(
                            item: _selected!,
                            speaker: _speaker,
                            onClose: () => setState(() => _selected = null),
                          ),
                          const SizedBox(height: 12),
                        ],
                        for (final item in visible) ...[
                          _Row(item: item, selected: _selected?.id == item.id, onTap: () => _select(item)),
                          const SizedBox(height: 8),
                        ],
                      ],
                    ),
            ),
          ],
        ),
      ),
    );
  }

  MapItemData? _selectedIn(List<MapItemData> visible) => visible.where((i) => i.id == _selected?.id).firstOrNull;

  void _toggle(NearFilter f) => setState(() {
    _filters.contains(f) ? _filters.remove(f) : _filters.add(f);
    if (_selected != null && !_visible.contains(_selected)) _selected = null;
  });

  void _setFitsOnly(bool on) {
    final app = context.profileState;
    if (on && (_data?.careers.isEmpty ?? true)) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          key: const Key('no-plan'),
          content: Text(
            app.l(
              'Make your plan in "Plan my path" first; then this shows what fits it.',
              'पहले "मेरा रास्ता" में योजना बनाइए; फिर यह दिखाएगा कि क्या सही बैठता है।',
              'आधी "माझा मार्ग" मध्ये योजना बनवा; मग हे काय जुळते ते दाखवेल.',
            ),
          ),
        ),
      );
      return;
    }
    setState(() {
      _fitsOnly = on;
      if (_selected != null && !_visible.contains(_selected)) _selected = null;
    });
  }
}

/// A small round button on the map (zoom, show everything).
class _MapButton extends StatelessWidget {
  const _MapButton({super.key, required this.icon, required this.tooltip, required this.onPressed});

  final IconData icon;
  final String tooltip;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) => Tooltip(
    message: tooltip,
    child: Material(
      color: K.surface,
      shape: const CircleBorder(side: BorderSide(color: K.line)),
      elevation: 2,
      child: InkWell(
        customBorder: const CircleBorder(),
        onTap: onPressed,
        child: SizedBox.square(dimension: 38, child: Icon(icon, size: 20, color: K.ink)),
      ),
    ),
  );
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

/// The area a mission's proof photo must be taken in, drawn as a plain ring sized for the current zoom.
/// (flutter_map's CircleLayer loops forever on web at street zoom, which blanked the ring and froze taps.)
class _ProofArea extends StatelessWidget {
  const _ProofArea({required this.point, required this.metres});

  final LatLng point;
  final double metres;

  @override
  Widget build(BuildContext context) {
    final camera = MapCamera.of(context);
    final edge = const Distance().offset(point, metres, 180);
    final px = (camera.getOffsetFromOrigin(point) - camera.getOffsetFromOrigin(edge)).distance.clamp(6.0, 4000.0);
    return IgnorePointer(
      child: MarkerLayer(
        markers: [
          Marker(
            point: point,
            width: px * 2,
            height: px * 2,
            child: Container(
              key: const Key('proof-area'),
              decoration: BoxDecoration(
                color: const Color(0x337A4106),
                shape: BoxShape.circle,
                border: Border.all(color: K.peachInk, width: 2),
              ),
            ),
          ),
        ],
      ),
    );
  }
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

/// Where the map is centred, in the student's language.
String _centreLabel(ProfileState app, MapCentreData c) => switch (c.source) {
  'location' => app.l('Near you', 'आपके पास', 'तुमच्या जवळ'),
  'district' when c.district != null => app.l('${c.district} district', '${c.district} ज़िला', '${c.district} जिल्हा'),
  _ => app.l(
    'Pune (add your district in your profile)',
    'पुणे (प्रोफ़ाइल में अपना ज़िला जोड़ें)',
    'पुणे (प्रोफाइलमध्ये तुमचा जिल्हा जोडा)',
  ),
};

/// "within 40 km" in each language's own word order.
String _within(ProfileState app, double km) {
  final d = '${km.toStringAsFixed(0)} km';
  return app.l('within $d', '$d के अंदर', '$d च्या आत');
}

String _about(ProfileState app, double km) => km < 1
    ? app.l('under 1 km', '1 km से कम', '1 km पेक्षा कमी')
    : '${app.l('about', 'लगभग', 'सुमारे')} ${km.toStringAsFixed(km < 10 ? 1 : 0)} km';

class _Row extends StatelessWidget {
  const _Row({required this.item, required this.selected, required this.onTap});

  final MapItemData item;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final colour = _kindColour[item.kind] ?? K.grey;
    return Material(
      key: Key('row-${item.id}'),
      color: selected ? K.blueTint : K.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: selected ? K.blue : K.line, width: selected ? 2 : 1),
      ),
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
                    Text(
                      item.title,
                      style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                    if (item.subtitle.isNotEmpty)
                      Text(item.subtitle, style: K.small, maxLines: 1, overflow: TextOverflow.ellipsis),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(_about(app, item.distanceKm), style: K.small),
                  if (item.kind == 'mission')
                    Tag(app.l('Open to you', 'आपके लिए खुला', 'तुमच्यासाठी खुले'))
                  else if (item.fits)
                    Tag(app.l('Fits your path', 'आपके रास्ते का', 'तुमच्या मार्गाचे'), blue: true),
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
  const _PinCard({required this.item, required this.speaker, required this.onClose});

  final MapItemData item;
  final Speaker speaker;
  final VoidCallback onClose;

  Future<void> _directions() async {
    final url = Uri.parse('https://www.google.com/maps/dir/?api=1&destination=${item.lat},${item.lon}');
    await launchUrl(url, mode: LaunchMode.externalApplication);
  }

  Future<void> _details(BuildContext context) async {
    final navigator = Navigator.of(context);
    final screen = switch (item.kind) {
      'institute' => PlaceScreen(placeId: item.id),
      'mentor' => MentorScreen(mentorId: item.id),
      'mission' => await _missionScreen(context),
      _ => null,
    };
    if (screen != null) await navigator.push(MaterialPageRoute<void>(builder: (_) => screen));
  }

  /// The one mission this pin is for (its task page); the missions list only if it cannot be found.
  Future<Widget> _missionScreen(BuildContext context) async {
    final app = context.profileState;
    try {
      final data = await app.api.villageMissions(lang: app.lang);
      final mission = data.missions.where((m) => m.id == item.subKind).firstOrNull;
      if (mission != null) return MissionScreen(mission: mission);
    } on ApiException {
      // fall back to the list, which shows its own error
    }
    return const MissionsScreen();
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
    // Where the pin is, in plain words: a mentor's pin is the centre of the area they cover, and an
    // opening is placed at its district centre, so directions there would mislead.
    final where = switch (item.kind) {
      'mentor' => app.l('the area they cover', 'वे इस इलाके में मदद करते हैं', 'ते या भागात मदत करतात'),
      'opening' => app.l('district centre', 'ज़िले का केंद्र', 'जिल्ह्याचे केंद्र'),
      _ => null,
    };
    final showDirections = item.kind == 'institute' || item.kind == 'mission';
    final showDetails = item.kind != 'opening';
    return Material(
      key: const Key('pin-card'),
      color: K.surface,
      elevation: 2,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(20),
        side: BorderSide(color: _kindColour[item.kind] ?? K.line, width: 2),
      ),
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
                IconButton(
                  key: const Key('close-pin'),
                  tooltip: app.l('Close', 'बंद करें', 'बंद करा'),
                  icon: const Icon(Icons.close),
                  onPressed: onClose,
                ),
              ],
            ),
            Text('$what · ${_about(app, item.distanceKm)}${where == null ? '' : ' · $where'}', style: K.small),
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
            if (showDirections || showDetails)
              Row(
                children: [
                  if (showDirections)
                    Expanded(
                      child: FilledButton.icon(
                        key: const Key('directions'),
                        icon: const Icon(Icons.directions),
                        label: Text(app.l('Directions', 'रास्ता', 'रस्ता')),
                        onPressed: _directions,
                      ),
                    ),
                  if (showDirections && showDetails) const SizedBox(width: 10),
                  if (showDetails)
                    Expanded(
                      child: item.kind == 'mentor'
                          ? FilledButton.icon(
                              key: const Key('details'),
                              icon: const Icon(Icons.person),
                              label: Text(app.l('See mentor', 'मेंटर देखें', 'मार्गदर्शक पहा')),
                              onPressed: () => _details(context),
                            )
                          : OutlinedButton.icon(
                              key: const Key('details'),
                              icon: const Icon(Icons.info_outline),
                              label: Text(app.l('Details', 'जानकारी', 'माहिती')),
                              onPressed: () => _details(context),
                            ),
                    ),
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
                ScreenHeader(
                  en: p.name,
                  hi: p.name,
                  mr: p.name,
                  below: Text('${p.kind.toUpperCase()} · ${p.taluka ?? p.district}, ${p.district}', style: K.small),
                ),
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
                                  : app.l(
                                      'Cost data not added yet',
                                      'खर्च की जानकारी अभी नहीं',
                                      'खर्चाची माहिती अजून नाही',
                                    ),
                            ),
                            trailing: c.inMyPlan
                                ? Tag(app.l('In your plan', 'आपकी योजना में', 'तुमच्या योजनेत'), blue: true)
                                : null,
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
