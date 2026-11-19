import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:test/test.dart';

const _user = {
  'id': '665f1c2ab3e4d5f6a7b8c9d0',
  'role': 'student',
  'name': 'Rahul',
  'lang': 'hi',
  'place': <String, dynamic>{},
  'phone_last4': '0001',
  'is_minor': true,
};

const _card = {
  'first_name': 'Rahul',
  'strengths': ['phone repair'],
  'interests': ['electronics'],
  'goals': ['work with computers'],
  'proud_moment': 'Fixed the school speaker',
  'verified': false,
  'share_code': 'K7Q2M9XA',
};

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

void main() {
  test('login stores the token and later calls send it', () async {
    final seen = <http.BaseRequest>[];
    final api = KaabilApi(
      baseUrl: 'http://srv',
      client: MockClient((req) async {
        seen.add(req);
        if (req.url.path == '/auth/verify') {
          expect(jsonDecode(req.body), {'phone': '+919800000001', 'code': '1234', 'lang': 'mr'});
          return _json({'access_token': 'TOKEN', 'expires_at': '2026-11-22T10:00:00Z', 'user': _user, 'is_new': true});
        }
        return _json(_user);
      }),
    );
    final login = await api.login('+919800000001', lang: 'mr');
    expect(login.isNew, isTrue);
    expect(login.user.isStudent, isTrue);
    expect(api.token, 'TOKEN');
    final me = await api.getMe();
    expect(seen.last.url.path, '/me');
    expect(seen.last.headers['Authorization'], 'Bearer TOKEN');
    expect(me.phoneLast4, '0001');
  });

  test('a chat turn sends form fields and audio, and reads the stage and card', () async {
    late http.Request seen;
    final api = KaabilApi(
      baseUrl: 'http://srv',
      token: 'T',
      client: MockClient((req) async {
        seen = req;
        return _json({
          'message_id': 'm1',
          'thread_id': '665f1c2ab3e4d5f6a7b8c9d1',
          'workflow': 'profile',
          'stage': 'saved',
          'reply_text': 'आपकी प्रोफ़ाइल सेव हो गई।',
          'reply_audio_url': 'http://srv/chat/audio/abc',
          'cards': [
            {'kind': 'profile', 'card': _card}
          ],
        });
      }),
    );
    final turn = await api
        .chatTurn(messageId: 'm1', lang: 'hi', threadId: '665f1c2ab3e4d5f6a7b8c9d1', action: 'agree', audio: [1, 2, 3]);
    expect(seen.url.path, '/chat/turn');
    expect(seen.headers['content-type'], startsWith('multipart/form-data'));
    final body = latin1.decode(seen.bodyBytes);
    for (final part in ['name="message_id"', 'name="action"', 'agree', 'name="thread_id"', 'name="audio"']) {
      expect(body, contains(part));
    }
    expect(turn.isDone, isTrue);
    expect(turn.cards.single.shareCode, 'K7Q2M9XA');
    expect(turn.cards.single.verified, isFalse);
    expect(turn.replyText, 'आपकी प्रोफ़ाइल सेव हो गई।');
  });

  test('progress and read-back are read during the interview', () {
    final turn = ChatTurn.fromJson({
      'message_id': 'm2',
      'thread_id': 't',
      'stage': 'readback',
      'reply_text': 'Is this right?',
      'readback': 'You repair phones.',
      'progress': {'asked': 3, 'max': 5},
    });
    expect((turn.asked, turn.maxQuestions, turn.readback), (3, 5, 'You repair phones.'));
    expect(turn.isDone, isFalse);
  });

  test('profile is null before "Know me" is finished, and can be edited and deleted', () async {
    final calls = <String>[];
    var saved = false;
    final api = KaabilApi(
      baseUrl: 'http://srv',
      token: 'T',
      client: MockClient((req) async {
        calls.add('${req.method} ${req.url.path}');
        if (req.method == 'DELETE') return http.Response('', 204);
        if (!saved) {
          return _json({
            'error': {'code': 'profile_not_found', 'message': 'Finish and confirm your profile first'}
          }, 404);
        }
        final fields = req.method == 'PATCH'
            ? (jsonDecode(req.body) as Map)['fields']
            : {
                'skills': ['phone repair']
              };
        return _json({
          'student_id': '665f1c2ab3e4d5f6a7b8c9d0',
          'fields': fields,
          'facts': <Object>[],
          'status': 'waiting_teacher',
          'card': _card,
          'updated_at': '2026-11-19T10:00:00Z',
        });
      }),
    );
    expect(await api.getProfile(), isNull);
    saved = true;
    final edited = await api.editProfile(const ProfileFields(skills: ['phone repair', 'soldering'], proudMoment: ' '));
    expect(edited.fields.skills, ['phone repair', 'soldering']);
    expect(edited.fields.proudMoment, isNull, reason: 'blank text is sent as null');
    expect(edited.verified, isFalse);
    await api.deleteProfile();
    expect(calls, ['GET /profile/me', 'PATCH /profile/me', 'DELETE /profile/me']);
  });

  test('studies are read from the profile and sent with only the values that fit the level', () async {
    late http.Request seen;
    final api = KaabilApi(
      baseUrl: 'http://srv',
      token: 'T',
      client: MockClient((req) async {
        seen = req;
        return _json({
          'student_id': '665f1c2ab3e4d5f6a7b8c9d0',
          'fields': <String, dynamic>{},
          'facts': <Object>[],
          'studies': {'course_level': 'school', 'class_level': 10, 'district': 'Satara', 'state': null},
          'status': 'waiting_teacher',
          'card': {..._card, 'studies': 'Class 10', 'place': 'Satara'},
        });
      }),
    );
    final profile = await api.editStudies(const Studies(
        courseLevel: 'school', classLevel: 10, courseName: 'B.Com', yearOfStudy: 2, district: ' Satara '));
    expect(seen.method, 'PUT');
    expect(seen.url.path, '/profile/me/studies');
    expect(jsonDecode(seen.body), {
      'course_level': 'school',
      'class_level': 10,
      'course_name': null,
      'year_of_study': null,
      'district': 'Satara',
      'state': null,
    });
    expect((profile.studies.classLevel, profile.studies.district), (10, 'Satara'));
    expect((profile.card!.studies, profile.card!.place), ('Class 10', 'Satara'));
  });

  test('the card language is asked for as ?lang=', () async {
    final urls = <Uri>[];
    final api = KaabilApi(
      baseUrl: 'http://srv',
      token: 'T',
      client: MockClient((req) async {
        urls.add(req.url);
        return _json({'card': {..._card, 'lang': 'hi', 'strengths': ['फ़ोन ठीक करना']}});
      }),
    );
    final card = await api.getCard('K7Q2M9XA', lang: 'hi');
    expect(card.lang, 'hi');
    expect(card.strengths, ['फ़ोन ठीक करना']);
    await api.getCard('K7Q2M9XA');
    expect(urls.map((u) => u.query), ['lang=hi', '']);
  });

  test('public card and share link', () async {
    final api = KaabilApi(
        baseUrl: 'http://srv/',
        client: MockClient((req) async => _json({
              'card': {..._card, 'verified': true}
            })));
    final card = await api.getCard('K7Q2M9XA');
    expect(card.verified, isTrue);
    expect(api.cardLink('K7Q2M9XA').toString(), 'http://srv/cards/K7Q2M9XA');
  });

  test('message ids are fresh and allowed by the server', () {
    final a = newMessageId();
    expect(a, matches(RegExp(r'^[A-Za-z0-9-]{8,64}$')));
    expect(newMessageId(), isNot(a));
  });
}
