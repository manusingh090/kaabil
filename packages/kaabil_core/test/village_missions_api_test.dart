import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:test/test.dart';

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

Map<String, dynamic> _mission({String? status, String? note}) => {
      'id': 'water_tank_check',
      'title': 'गाँव की पानी की टंकी की जाँच',
      'why': 'पंचायत गर्मी से पहले मरम्मत की योजना बना सके।',
      'steps': ['एक', 'दो', 'तीन'],
      'skill': 'फ़ील्ड सर्वे',
      'pay': {'student': 70, 'mentor': 10, 'kaabil': 20},
      'funded_by': 'CSR partner (demo)',
      'minutes': 45,
      'task_id': status == null ? null : '665f1c2ab3e4d5f6a7b8c9d1',
      'status': status,
      'mentor_note': note,
      'submitted_at': null,
    };

void main() {
  test('student: list, accept and send a photo', () async {
    final seen = <String>[];
    final proofBodies = <String>[];
    final api = KaabilApi(
      baseUrl: 'http://srv',
      client: MockClient((req) async {
        seen.add('${req.method} ${req.url.path}${req.url.query.isEmpty ? '' : '?${req.url.query}'}');
        switch (req.url.path) {
          case '/missions':
            return _json({
              'has_mentor': true,
              'earnings': {'approved': 1, 'owed': 0, 'held_for_guardian': 70},
              'missions': [_mission(status: 'redo', note: 'Show the taps too'), _mission()],
            });
          case '/missions/water_tank_check/accept':
            return _json(_mission(status: 'accepted'));
          case '/missions/water_tank_check/proof':
            expect(req.headers['content-type'], startsWith('multipart/form-data'));
            expect(utf8.decode(req.bodyBytes, allowMalformed: true), contains('name="photo"'));
            proofBodies.add(utf8.decode(req.bodyBytes, allowMalformed: true));
            return _json({'task_id': '665f1c2ab3e4d5f6a7b8c9d1', 'status': 'submitted', 'note': 'Sent'});
        }
        return _json({}, 404);
      }),
    );
    final list = await api.villageMissions(lang: 'hi');
    expect(list.hasMentor, isTrue);
    expect(list.earnings.heldForGuardian, 70);
    expect(list.earnings.total, 70);
    expect(list.missions.first.canSendPhoto, isTrue);
    expect(list.missions.first.mentorNote, 'Show the taps too');
    expect(list.missions.last.isMine, isFalse);
    expect(list.missions.last.pay.total, 100);

    final accepted = await api.acceptVillageMission('water_tank_check', lang: 'hi');
    expect(accepted.status, 'accepted');
    final sent = await api.sendMissionProof('water_tank_check', [0xff, 0xd8, 0xff]);
    expect(sent.status, 'submitted');
    await api.sendMissionProof('water_tank_check', [0xff, 0xd8, 0xff], lat: 18.52, lng: 73.86, accuracyM: 12.0);
    expect(proofBodies.first, isNot(contains('name="lat"')));
    expect(proofBodies.last, allOf(contains('name="lat"'), contains('18.52'), contains('name="accuracy_m"')));
    expect(seen, [
      'GET /missions?lang=hi',
      'POST /missions/water_tank_check/accept?lang=hi',
      'POST /missions/water_tank_check/proof',
      'POST /missions/water_tank_check/proof',
    ]);
  });

  test('accept without a mentor gives the server code', () async {
    final api = KaabilApi(
      baseUrl: 'http://srv',
      client: MockClient((req) async => _json({
            'error': {'code': 'join_mentor_first', 'message': 'Join a mentor group first'}
          }, 409)),
    );
    expect(
      () => api.acceptVillageMission('water_tank_check'),
      throwsA(isA<ApiException>().having((e) => e.code, 'code', 'join_mentor_first')),
    );
  });

  test('mentor: missions to sign, the photo, and a decision', () async {
    final api = KaabilApi(
      baseUrl: 'http://srv',
      client: MockClient((req) async {
        switch (req.url.path) {
          case '/mentor/missions':
            return _json([
              {
                'task_id': 't1',
                'student_id': 's1',
                'student_name': 'Rahul',
                'cohort_name': 'Sarkari naukri study group',
                'mission_id': 'water_tank_check',
                'title': 'Check the village water tank',
                'photo_shows': 'A village water tank',
                'pay': {'student': 70, 'mentor': 10, 'kaabil': 20},
                'submitted_at': '2026-11-25T10:30:00Z',
                'attempts': 1,
                'check': {
                  'shows_task': 'met',
                  'what_it_shows': 'A water tank',
                  'faces_present': false,
                  'ai_checked': true,
                  'reused': false,
                  'gps': 'present',
                  'lat': 18.52,
                  'lng': 73.86,
                  'taken_at': '2026-11-25T10:00:00+05:30',
                  'time': 'met',
                  'camera': 'samsung SM-A155F',
                  'software': null,
                  'edited_with': null,
                  'content_credentials': false,
                  'ai_tool': null,
                  'looks_ai_made': 'no',
                  'ai_clues': '',
                  'ai_generated': 'no_signs',
                  'place': 'met',
                  'place_from': 'photo',
                  'site_village': 'Limb',
                  'site_distance_m': 12,
                  'site_radius_m': 25,
                  'site_approximate': false,
                  'reused_from': null,
                  'look': 'fine',
                  'summary': 'Looks fine',
                },
                'flags': <String>[],
              }
            ]);
          case '/missions/tasks/t1/photo':
            expect(req.headers['authorization'], 'Bearer tok');
            return http.Response.bytes([0xff, 0xd8], 200, headers: {'content-type': 'image/jpeg'});
          case '/mentor/missions/t1/decide':
            expect(jsonDecode(req.body), {'decision': 'approve'});
            return _json({'task_id': 't1', 'status': 'approved', 'student_rupees': 70, 'mentor_rupees': 10});
        }
        return _json({}, 404);
      }),
    )..token = 'tok';
    final [review] = await api.missionsToSign();
    expect(review.check.gps, 'present');
    expect(review.check.lat, 18.52);
    expect(review.check.camera, 'samsung SM-A155F');
    expect(review.check.aiGenerated, 'no_signs');
    expect((review.check.place, review.check.placeFrom, review.check.siteVillage), ('met', 'photo', 'Limb'));
    expect((review.check.siteDistanceM, review.check.siteRadiusM), (12, 25));
    expect((review.check.look, review.check.summary), ('fine', 'Looks fine'));
    expect(review.flags, isEmpty);
    expect(review.cohortName, 'Sarkari naukri study group');
    expect(review.pay.mentor, 10);
    expect(await api.missionPhoto('t1'), [0xff, 0xd8]);
    final decided = await api.decideMission('t1', approve: true);
    expect(decided.studentRupees, 70);
    expect(decided.mentorRupees, 10);
  });

  test('profile carries the Proofs of Skill', () {
    final profile = ProfileData.fromJson({
      'student_id': 's1',
      'fields': <String, dynamic>{},
      'status': 'verified',
      'proofs': [
        {
          'mission_id': 'water_tank_check',
          'title': 'Check the tank',
          'skill': 'Field survey',
          'verified_on': '2026-11-25'
        }
      ],
    });
    expect(profile.proofs.single.skill, 'Field survey');
    expect(profile.proofs.single.verifiedOn, DateTime(2026, 11, 25));
  });
}
