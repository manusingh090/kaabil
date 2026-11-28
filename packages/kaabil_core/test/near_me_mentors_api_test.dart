import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:test/test.dart';

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

void main() {
  test('near me sends the position only when given and keeps the map for the next opening', () async {
    final seen = <Uri>[];
    final api = KaabilApi(
      baseUrl: 'http://srv',
      token: 'T',
      client: MockClient((req) async {
        seen.add(req.url);
        return _json({
          'centre': {'lat': 17.68, 'lon': 74.02, 'source': 'district', 'district': 'Satara', 'label': 'Satara district'},
          'radius_km': 40,
          'items': [
            {
              'id': 'govt_iti_satara',
              'kind': 'institute',
              'sub_kind': 'iti',
              'lat': 17.69,
              'lon': 74.006,
              'title': 'Government ITI Satara',
              'subtitle': 'ITI',
              'distance_km': 1.2,
              'fits': true,
              'approximate': true,
            },
          ],
          'counts': {'institutes': 1, 'institutes_fit': 1, 'mentors': 0, 'jobs': 1, 'internships': 2, 'tasks': 0, 'missions': 8},
          'careers': ['Electrician (ITI)'],
        });
      }),
    );
    final map = await api.nearMe();
    expect(seen.last.queryParameters.containsKey('lat'), isFalse);
    expect(map.centre.label, 'Satara district');
    expect(map.items.single.fits, isTrue);
    expect(map.counts.work, 3);
    final again = NearMeData.fromJson(jsonDecode(jsonEncode(map.toJson())) as Map<String, dynamic>);
    expect(again.items.single.title, 'Government ITI Satara');

    await api.nearMe(lat: 17.7, lon: 74.02, radiusKm: 25);
    expect(seen.last.queryParameters, containsPair('lat', '17.70000'));
    expect(seen.last.queryParameters, containsPair('radius_km', '25'));
  });

  test('cohorts carry the mentor number and why Kaabil suggested them; voice notes get a plain link', () async {
    final api = KaabilApi(
      baseUrl: 'http://srv',
      token: 'T',
      client: MockClient((req) async => _json([
            {
              'id': 'c1',
              'name': 'Satara crew',
              'about': '',
              'mentor': {'id': 'm1', 'name': 'Ravi', 'phone': '+919800020001', 'title': 'Electrician', 'organisation': null},
              'career_ids': ['iti_electrician'],
              'career_titles': ['Electrician'],
              'district': 'Satara',
              'languages': ['mr'],
              'open': true,
              'announce_only': false,
              'pinned': null,
              'capacity': 30,
              'members_count': 2,
              'my_status': 'member',
              'conversation_id': 'g1',
              'score': 3.5,
              'why': ['In your district (Satara)'],
            },
          ])),
    );
    final cohorts = await api.findCohorts();
    expect(cohorts.single.mentor.phone, '+919800020001');
    expect(cohorts.single.joined, isTrue);
    expect(cohorts.single.why, ['In your district (Satara)']);
    expect(api.voiceNoteUrl('g1', 'msg1').toString(), 'http://srv/conversations/g1/audio/msg1');
  });
}
