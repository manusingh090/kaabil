import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:test/test.dart';

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

Map<String, dynamic> _module({bool owned = false, int price = 49, int sales = 0}) => {
      'id': '665f1c2ab3e4d5f6a7b8c9e1',
      'title': 'Numbers fast',
      'about': 'Shortcuts',
      'career_ids': ['bank_clerk'],
      'career_titles': ['Bank clerk'],
      'lang': 'en',
      'price': price,
      'mentor': {'id': 'm1', 'name': 'Meena', 'title': 'Bank officer', 'phone': '+919800020004'},
      'lesson_count': 1,
      'lessons': [
        {'title': 'Percentages', 'body': owned ? '10% is one place left' : null, 'link': null}
      ],
      'owned': owned,
      'active': true,
      'fits_your_plan': true,
      'sales': sales,
      'earned': sales * 40,
    };

void main() {
  test('mentor modules: create, list with sales; student browses and buys', () async {
    final seen = <String>[];
    final bodies = <String, dynamic>{};
    final api = KaabilApi(
      baseUrl: 'http://srv',
      client: MockClient((req) async {
        seen.add('${req.method} ${req.url.path}');
        if (req.body.isNotEmpty) bodies[req.url.path] = jsonDecode(req.body);
        switch ('${req.method} ${req.url.path}') {
          case 'POST /mentor/modules':
            return _json(_module(owned: true), 201);
          case 'GET /mentor/modules':
            return _json({
              'modules': [_module(owned: true, sales: 1)],
              'sales': [
                {
                  'module_id': '665f1c2ab3e4d5f6a7b8c9e1',
                  'module_title': 'Numbers fast',
                  'student_name': 'Priya',
                  'price': 49,
                  'mentor_rupees': 40,
                  'status': 'simulated',
                  'created_at': '2026-11-28T10:00:00Z',
                }
              ],
              'earned': 40,
              'kaabil_share_percent': 20,
            });
          case 'GET /modules':
            return _json([_module()]);
          case 'POST /modules/665f1c2ab3e4d5f6a7b8c9e1/buy':
            return _json({'module': _module(owned: true), 'price': 49, 'status': 'simulated', 'note': 'Recorded'});
        }
        return _json({}, 404);
      }),
    );
    final made = await api.createModule(
      title: 'Numbers fast',
      careerIds: ['bank_clerk'],
      price: 49,
      lessons: const [LessonData(title: 'Percentages', body: '10% is one place left')],
    );
    expect(made.owned, isTrue);
    expect((bodies['/mentor/modules'] as Map)['lessons'], [
      {'title': 'Percentages', 'body': '10% is one place left'}
    ]);
    final mine = await api.myModules();
    expect((mine.earned, mine.sales.single.studentName, mine.modules.single.sales), (40, 'Priya', 1));

    final [shop] = await api.browseModules();
    expect(shop.lessons.single.locked, isTrue);
    expect((shop.free, shop.fitsYourPlan, shop.mentor?.name), (false, true, 'Meena'));
    final bought = await api.buyModule(shop.id);
    expect(bought.module.lessons.single.body, '10% is one place left');
    expect(seen, [
      'POST /mentor/modules',
      'GET /mentor/modules',
      'GET /modules',
      'POST /modules/665f1c2ab3e4d5f6a7b8c9e1/buy',
    ]);
  });

  test('mentor jobs: both sources, mentees, refer to a WhatsApp job', () async {
    Object? referBody;
    final api = KaabilApi(
      baseUrl: 'http://srv',
      client: MockClient((req) async {
        switch (req.url.path) {
          case '/mentor/jobs':
            return _json([
              {
                'source': 'opening',
                'id': 'gvt_electrician_apprentice',
                'title': 'Electrician apprentice',
                'employer': 'Gram Vikas Trust',
                'kind': 'internship',
                'career_ids': ['iti_electrician'],
                'fits_your_paths': true,
                'referred': ['s1'],
              },
              {
                'source': 'employer_job',
                'id': '665f1c2ab3e4d5f6a7b8c9f0',
                'title': 'Shop helper',
                'employer': 'Patil Kirana',
                'kind': 'day',
                'place': 'Limb',
                'pay': '₹400 a day',
                'openings': 2,
              },
            ]);
          case '/mentor/mentees':
            return _json([
              {
                'id': 's1',
                'name': 'Priya',
                'phone': '+919000000001',
                'studies': 'B.Com, year 2',
                'careers': ['Bank clerk'],
                'via': 'group',
                'cohorts': ['Sarkari naukri study group'],
                'joined_at': '2026-10-29T10:00:00Z',
                'has_card': true,
                'proofs': 1,
                'to_sign': 2,
                'referrals': 1,
                'vouched': 1,
              }
            ]);
          case '/referrals':
            referBody = jsonDecode(req.body);
            return _json({
              'id': 'r1',
              'opening': null,
              'job': {'source': 'employer_job', 'id': '665f1c2ab3e4d5f6a7b8c9f0', 'title': 'Shop helper', 'kind': 'day'},
              'student': null,
              'mentor_name': 'Meena',
              'note': '',
              'status': 'sent',
              'created_at': '2026-11-28T10:00:00Z',
            });
        }
        return _json({}, 404);
      }),
    );
    final jobs = await api.mentorJobs();
    expect(jobs.first.referred, ['s1']);
    expect((jobs.last.fromWhatsApp, jobs.last.pay, jobs.last.openings), (true, '₹400 a day', 2));
    final [mentee] = await api.mentees();
    expect(mentee.careers, ['Bank clerk']);
    expect((mentee.via, mentee.cohorts.single, mentee.hasCard, mentee.proofs, mentee.toSign), ('group', 'Sarkari naukri study group', true, 1, 2));
    expect(mentee.joinedAt, DateTime.utc(2026, 10, 29, 10));
    final r = await api.referToJob(mentee.id, jobs.last);
    expect(referBody, {'student_id': 's1', 'employer_job_id': '665f1c2ab3e4d5f6a7b8c9f0', 'note': ''});
    expect(r.job?.title, 'Shop helper');
  });
}
