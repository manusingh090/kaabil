import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:test/test.dart';

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

const _details = {
  'shop': 'Gupta Kirana',
  'role': 'Shop helper',
  'village': 'Rampur',
  'days': 'Mon-Sat',
  'hours': '4-8 pm',
  'openings': 1,
  'pay': 6000,
  'period': 'month',
};

Map<String, dynamic> _hire(String status, {String? phone}) => {
      'id': 'h1',
      'job_id': 'j1',
      'role': 'Shop helper',
      'status': status,
      'first_name': 'Priya',
      'studies': 'B.Com, year 2',
      'place': 'Satara, Maharashtra',
      'skills': ['Accounts', 'Talking to customers'],
      'card_verified': true,
      'phone': phone,
      'attempts': 1,
      'check': {'shows_task': 'met', 'look': 'fine', 'summary': 'Looks fine'},
      'flags': <String>[],
      'employer_note': null,
    };

void main() {
  test('student job feed carries the hire and the employer only after accept', () {
    final open = VillageJob.fromJson({'id': 'j1', 'details': _details, 'interested': false});
    expect((open.hireStatus, open.canSendProof, open.employerPhone), (null, false, null));
    final accepted = VillageJob.fromJson({
      'id': 'j1',
      'details': _details,
      'interested': true,
      'hire_id': 'h1',
      'hire_status': 'accepted',
      'employer_name': 'Gupta Kirana',
      'employer_phone': '+919800000040',
    });
    expect((accepted.canSendProof, accepted.employerName), (true, 'Gupta Kirana'));
  });

  test('proof, hires, decide, confirm and the photo call the right endpoints', () async {
    final seen = <String>[];
    final bodies = <String>[];
    final api = KaabilApi(
      baseUrl: 'http://srv',
      client: MockClient((req) async {
        seen.add('${req.method} ${req.url.path}${req.url.query.isEmpty ? '' : '?${req.url.query}'}');
        bodies.add(utf8.decode(req.bodyBytes, allowMalformed: true));
        switch (req.url.path) {
          case '/jobs/j1/proof':
            return _json({'hire_id': 'h1', 'status': 'proof_sent'});
          case '/employer/hires':
            return _json([_hire('proof_sent', phone: '+919800000001')]);
          case '/employer/hires/h1/decide':
            return _json(_hire('accepted', phone: '+919800000001'));
          case '/employer/hires/h1/confirm':
            return _json(_hire('confirmed', phone: '+919800000001'));
          case '/hires/h1/photo':
            return http.Response.bytes([0xff, 0xd8], 200, headers: {'content-type': 'image/jpeg'});
        }
        return _json({}, 404);
      }),
    )..token = 'tok';

    await api.sendJobProof('j1', [0xff, 0xd8, 0xff], lat: 18.5, lng: 73.8, accuracyM: 10);
    expect(bodies.last, allOf(contains('name="photo"'), contains('name="lat"'), contains('name="accuracy_m"')));
    final [hire] = await api.employerHires(jobId: 'j1');
    expect((hire.firstName, hire.skills.length, hire.check?.summary), ('Priya', 2, 'Looks fine'));
    final accepted = await api.decideHire('h1', accept: true);
    expect((accepted.status, accepted.phone), ('accepted', '+919800000001'));
    expect(jsonDecode(bodies.last), {'decision': 'accept'});
    await api.confirmHire('h1', done: false, note: 'Show the shelves');
    expect(jsonDecode(bodies.last), {'decision': 'redo', 'note': 'Show the shelves'});
    expect(await api.hirePhoto('h1'), [0xff, 0xd8]);
    expect(seen, [
      'POST /jobs/j1/proof',
      'GET /employer/hires?job_id=j1',
      'POST /employer/hires/h1/decide',
      'POST /employer/hires/h1/confirm',
      'GET /hires/h1/photo',
    ]);
  });
}
