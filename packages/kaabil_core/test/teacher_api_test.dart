import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:test/test.dart';

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

void main() {
  test('a student joins with the code upper case and sees the class', () async {
    final api = KaabilApi(
      baseUrl: 'http://srv',
      client: MockClient((req) async {
        expect(req.url.path, '/me/class');
        expect(jsonDecode(req.body), {'join_code': 'AB23CD'});
        return _json({
          'id': '665f1c2ab3e4d5f6a7b8c9d0',
          'role': 'student',
          'name': 'Rahul',
          'lang': 'hi',
          'place': <String, dynamic>{},
          'phone_last4': '0001',
          'is_minor': true,
          'class_id': '665f1c2ab3e4d5f6a7b8c9d9',
          'school_class': {'name': 'B.Com 2', 'institution': 'Satara College'},
        });
      }),
    );
    final me = await api.joinClass(' ab23cd ');
    expect(me.inClass, isTrue);
    expect(me.className, 'B.Com 2');
    expect(me.institution, 'Satara College');
  });

  test('teacher calls: classes, profiles to check, verify, alerts', () async {
    final seen = <String>[];
    final api = KaabilApi(
      baseUrl: 'http://srv',
      client: MockClient((req) async {
        seen.add('${req.method} ${req.url.path}');
        switch (req.url.path) {
          case '/teacher/classes':
            return _json([
              {
                'id': 'c1',
                'name': 'B.Com 2',
                'institution': 'Satara College',
                'join_code': 'AB23CD',
                'student_count': 3
              }
            ]);
          case '/teacher/profiles':
            return _json([
              {
                'student_id': 's1',
                'name': 'Rahul',
                'class_name': 'B.Com 2',
                'fields': {
                  'skills': ['phone repair']
                },
                'studies': {'course_level': 'ug', 'course_name': 'B.Com', 'year_of_study': 2},
                'status': 'waiting_teacher',
                'card': {
                  'first_name': 'Rahul',
                  'strengths': ['phone repair'],
                  'interests': [],
                  'goals': []
                },
                'updated_at': '2026-11-21T10:00:00Z',
              }
            ]);
          case '/teacher/profiles/s1/verify':
            expect(jsonDecode(req.body), {'decision': 'request_changes', 'note': 'Add tailoring'});
            return _json({
              'student_id': 's1',
              'name': 'Rahul',
              'class_name': 'B.Com 2',
              'fields': <String, dynamic>{},
              'studies': <String, dynamic>{},
              'status': 'changes_requested',
              'card': null,
              'teacher_note': 'Add tailoring',
              'updated_at': '2026-11-21T10:00:00Z',
            });
          case '/teacher/alerts':
            return _json([
              {
                'id': 'a1',
                'kind': 'distress',
                'student_id': 's1',
                'student_name': 'Rahul',
                'detail': 'Please check on this student.',
                'created_at': '2026-11-21T10:00:00Z',
              }
            ]);
        }
        return _json({}, 404);
      }),
    );
    final classes = await api.teacherClasses();
    expect(classes.single.joinCode, 'AB23CD');
    expect(classes.single.studentCount, 3);
    final waiting = await api.profilesToCheck();
    expect(waiting.single.card?.strengths, ['phone repair']);
    expect(waiting.single.studies.courseName, 'B.Com');
    final changed = await api.checkProfile('s1', verify: false, note: ' Add tailoring ');
    expect(changed.status, 'changes_requested');
    final alerts = await api.teacherAlerts();
    expect(alerts.single.kind, 'distress');
    expect(seen, contains('POST /teacher/profiles/s1/verify'));
  });

  test('teacher students: the list and one student', () async {
    final row = {
      'student_id': '665f1c2ab3e4d5f6a7b8c9d0',
      'name': 'Rahul',
      'phone_last4': '0001',
      'class_id': '665f1c2ab3e4d5f6a7b8c9d9',
      'class_name': 'B.Com 2',
      'studies': {'course_level': 'ug', 'course_name': 'B.Com', 'year_of_study': 2, 'district': 'Satara'},
      'studies_label': 'B.Com, year 2',
      'place': 'Satara',
      'know_me': 'verified',
      'path_count': 7,
      'top_paths': ['Accountant (Tally + GST)'],
      'money': {'eligible': 1, 'not_sure': 2, 'not_eligible': 1},
      'open_alerts': 0,
      'signed_up_at': '2026-11-20T10:00:00Z',
    };
    final seen = <String>[];
    final api = KaabilApi(
      baseUrl: 'http://srv',
      token: 'T',
      client: MockClient((req) async {
        seen.add('${req.url.path}?${req.url.query}');
        if (req.url.path == '/teacher/students') return _json([row]);
        return _json({
          ...row,
          'money': null,
          'fields': {
            'skills': ['phone repair'],
            'interests': [],
            'goals': []
          },
          'paths': [
            {'career_id': 'accountant', 'title': 'Accountant (Tally + GST)', 'fit': 'strong'},
          ],
          'schemes': [
            {'scheme_id': 'pm_usp_csss', 'short_name': 'Central Sector Scholarship', 'status': 'not_sure'},
          ],
          'alerts': [],
        });
      }),
    );
    final list = await api.teacherStudents(classId: '665f1c2ab3e4d5f6a7b8c9d9');
    final r = list.single;
    expect((r.knowMe, r.pathCount, r.eligible, r.notSure, r.moneyChecked), ('verified', 7, 1, 2, true));
    expect((r.studies.courseName, r.studiesLabel, r.place), ('B.Com', 'B.Com, year 2', 'Satara'));
    final d = await api.teacherStudent(r.studentId);
    expect(d.summary.moneyChecked, isFalse);
    expect(d.fields!.skills, ['phone repair']);
    expect((d.paths.single.title, d.schemes.single.status), ('Accountant (Tally + GST)', 'not_sure'));
    expect(
        seen, ['/teacher/students?class_id=665f1c2ab3e4d5f6a7b8c9d9', '/teacher/students/665f1c2ab3e4d5f6a7b8c9d0?']);
  });
}
