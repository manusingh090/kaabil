/// Near me (server/openapi.json, tag "near me (map)"): institutes that fit the student's paths, mentors
/// and openings near them, and counts. One light request for the map; details on tap.
library;

import 'models.dart' show Json;

double _d(Object? v) => (v as num?)?.toDouble() ?? 0;

/// Where the map is centred: the device's position, the student's district, or a default.
class MapCentreData {
  const MapCentreData({required this.lat, required this.lon, required this.source, required this.label, this.district});

  factory MapCentreData.fromJson(Json j) => MapCentreData(
        lat: _d(j['lat']),
        lon: _d(j['lon']),
        source: (j['source'] as String?) ?? 'default',
        label: (j['label'] as String?) ?? '',
        district: j['district'] as String?,
      );

  final double lat;
  final double lon;

  /// location, district or default.
  final String source;
  final String label;
  final String? district;

  Json toJson() => {'lat': lat, 'lon': lon, 'source': source, 'label': label, 'district': district};
}

/// One pin: [kind] is institute, mentor or opening; [subKind] is iti / polytechnic / college,
/// job / internship / task, or mentor.
class MapItemData {
  const MapItemData({
    required this.id,
    required this.kind,
    required this.subKind,
    required this.lat,
    required this.lon,
    required this.title,
    required this.subtitle,
    required this.distanceKm,
    required this.fits,
    required this.approximate,
    this.radiusM,
  });

  factory MapItemData.fromJson(Json j) => MapItemData(
        id: j['id'] as String,
        kind: j['kind'] as String,
        subKind: (j['sub_kind'] as String?) ?? '',
        lat: _d(j['lat']),
        lon: _d(j['lon']),
        title: (j['title'] as String?) ?? '',
        subtitle: (j['subtitle'] as String?) ?? '',
        distanceKm: _d(j['distance_km']),
        fits: (j['fits'] as bool?) ?? false,
        approximate: (j['approximate'] as bool?) ?? false,
        radiusM: j['radius_m'] as int?,
      );

  final String id;
  final String kind;
  final String subKind;
  final double lat;
  final double lon;
  final String title;
  final String subtitle;
  final double distanceKm;

  /// Leads to (or helps with) a path in the student's plan.
  final bool fits;
  final bool approximate;

  /// Gaon Missions: the proof photo should be taken within this many metres of the pin.
  final int? radiusM;

  Json toJson() => {
        'id': id,
        'kind': kind,
        'sub_kind': subKind,
        'lat': lat,
        'lon': lon,
        'title': title,
        'subtitle': subtitle,
        'distance_km': distanceKm,
        'fits': fits,
        'approximate': approximate,
        if (radiusM != null) 'radius_m': radiusM,
      };
}

class JobCountsData {
  const JobCountsData({
    this.institutes = 0,
    this.institutesFit = 0,
    this.mentors = 0,
    this.jobs = 0,
    this.internships = 0,
    this.tasks = 0,
    this.missions = 0,
    this.note = '',
  });

  factory JobCountsData.fromJson(Json j) => JobCountsData(
        institutes: (j['institutes'] as int?) ?? 0,
        institutesFit: (j['institutes_fit'] as int?) ?? 0,
        mentors: (j['mentors'] as int?) ?? 0,
        jobs: (j['jobs'] as int?) ?? 0,
        internships: (j['internships'] as int?) ?? 0,
        tasks: (j['tasks'] as int?) ?? 0,
        missions: (j['missions'] as int?) ?? 0,
        note: (j['note'] as String?) ?? '',
      );

  final int institutes;
  final int institutesFit;
  final int mentors;
  final int jobs;
  final int internships;
  final int tasks;
  final int missions;
  final String note;

  int get work => jobs + internships + tasks;

  Json toJson() => {
        'institutes': institutes,
        'institutes_fit': institutesFit,
        'mentors': mentors,
        'jobs': jobs,
        'internships': internships,
        'tasks': tasks,
        'missions': missions,
        'note': note,
      };
}

/// `GET /map`.
class NearMeData {
  const NearMeData({
    required this.centre,
    required this.radiusKm,
    required this.items,
    required this.counts,
    required this.careers,
  });

  factory NearMeData.fromJson(Json j) => NearMeData(
        centre: MapCentreData.fromJson((j['centre'] as Json?) ?? const {}),
        radiusKm: _d(j['radius_km']),
        items: ((j['items'] as List?) ?? const []).cast<Json>().map(MapItemData.fromJson).toList(),
        counts: JobCountsData.fromJson((j['counts'] as Json?) ?? const {}),
        careers: ((j['careers'] as List?) ?? const []).map((e) => '$e').toList(),
      );

  final MapCentreData centre;
  final double radiusKm;
  final List<MapItemData> items;
  final JobCountsData counts;

  /// Titles of the plan paths "fits" was checked against.
  final List<String> careers;

  /// For caching the last map on the phone, so it opens at once next time.
  Json toJson() => {
        'centre': centre.toJson(),
        'radius_km': radiusKm,
        'items': items.map((i) => i.toJson()).toList(),
        'counts': counts.toJson(),
        'careers': careers,
      };
}

class PlaceCareerData {
  const PlaceCareerData({
    required this.careerId,
    required this.title,
    required this.inMyPlan,
    required this.hasCost,
    this.netLow,
    this.netHigh,
    this.paybackMonth,
  });

  factory PlaceCareerData.fromJson(Json j) => PlaceCareerData(
        careerId: j['career_id'] as String,
        title: (j['title'] as String?) ?? '',
        inMyPlan: (j['in_my_plan'] as bool?) ?? false,
        hasCost: (j['has_cost'] as bool?) ?? false,
        netLow: j['net_low'] as int?,
        netHigh: j['net_high'] as int?,
        paybackMonth: j['payback_month'] as int?,
      );

  final String careerId;
  final String title;
  final bool inMyPlan;
  final bool hasCost;
  final int? netLow;
  final int? netHigh;
  final int? paybackMonth;
}

/// `GET /places/{id}`: one institute.
class PlaceData {
  const PlaceData({
    required this.id,
    required this.kind,
    required this.name,
    required this.district,
    required this.state,
    required this.lat,
    required this.lon,
    required this.approximate,
    required this.courses,
    required this.careers,
    required this.listing,
    required this.source,
    required this.directionsUrl,
    this.taluka,
  });

  factory PlaceData.fromJson(Json j) => PlaceData(
        id: j['id'] as String,
        kind: (j['kind'] as String?) ?? '',
        name: (j['name'] as String?) ?? '',
        district: (j['district'] as String?) ?? '',
        taluka: j['taluka'] as String?,
        state: (j['state'] as String?) ?? '',
        lat: _d(j['lat']),
        lon: _d(j['lon']),
        approximate: (j['approximate'] as bool?) ?? true,
        courses: ((j['courses'] as List?) ?? const []).map((e) => '$e').toList(),
        careers: ((j['careers'] as List?) ?? const []).cast<Json>().map(PlaceCareerData.fromJson).toList(),
        listing: (j['listing'] as String?) ?? '',
        source: (j['source'] as String?) ?? '',
        directionsUrl: (j['directions_url'] as String?) ?? '',
      );

  final String id;
  final String kind;
  final String name;
  final String district;
  final String? taluka;
  final String state;
  final double lat;
  final double lon;
  final bool approximate;
  final List<String> courses;
  final List<PlaceCareerData> careers;
  final String listing;
  final String source;
  final String directionsUrl;
}
