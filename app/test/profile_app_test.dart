import 'dart:convert';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_app/app/theme.dart';
import 'package:kaabil_app/profile/ui.dart';
import 'package:kaabil_app/profile/app.dart';
import 'package:kaabil_app/profile/reply_player.dart';
import 'package:kaabil_app/profile/screens/know_me_screen.dart';
import 'package:kaabil_app/profile/screens/profile_screen.dart';
import 'package:kaabil_app/profile/state.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:shared_preferences/shared_preferences.dart';

const _user = {
  'id': '665f1c2ab3e4d5f6a7b8c9d0',
  'role': 'student',
  'name': 'Rahul',
  'lang': 'en',
  'phone_last4': '0001',
  'is_minor': true,
};
const _card = {
  'first_name': 'Rahul',
  'strengths': ['phone repair'],
  'interests': ['electronics'],
  'goals': ['work with computers'],
  'share_code': 'K7Q2M9XA',
};

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

class _SilentPlayer implements ReplyPlayer {
  final played = <String>[];
  int unlocks = 0;
  @override
  void unlock() => unlocks++;
  @override
  Future<bool> play(String url) async {
    played.add(url);
    return true;
  }

  @override
  Future<void> stop() async {}
  @override
  Future<void> dispose() async {}
}

/// The saved profile as the server returns it, with whatever studies were last sent.
extension on _FakeServer {
  http.Response _profile() => _json({
    'student_id': _user['id'],
    'fields': {
      'skills': ['phone repair'],
    },
    'facts': [],
    'studies': studies,
    'status': 'saved',
    'card': {
      ..._card,
      'lang': cardLang,
      if (cardLang == 'hi') 'strengths': ['फ़ोन ठीक करना'],
      if (studies['class_level'] != null) 'studies': 'Class ${studies['class_level']}',
    },
  });
}

/// A fake server: login, profile (404 until saved) and a three-step interview.
class _FakeServer {
  final requests = <String>[];
  bool saved = false;
  int turns = 0;
  Map<String, dynamic> studies = {};
  String cardLang = 'en';
  String? loginPhone;

  Future<http.Response> handle(http.Request req) async {
    requests.add('${req.method} ${req.url.path}');
    if (req.url.queryParameters['lang'] case final lang?) cardLang = lang;
    switch (req.url.path) {
      case '/auth/verify':
        loginPhone = (jsonDecode(req.body) as Map)['phone'] as String?;
        return _json({'access_token': 'T', 'expires_at': '2026-11-22T10:00:00Z', 'user': _user, 'is_new': true});
      case '/profile/me/studies':
        studies = (jsonDecode(req.body) as Map).cast<String, dynamic>();
        return _profile();
      case '/profile/me':
        return saved
            ? _profile()
            : _json({
                'error': {'code': 'profile_not_found', 'message': 'Finish and confirm your profile first'},
              }, 404);
      case '/chat/turn':
        turns++;
        final body = latin1.decode(req.bodyBytes);
        final base = {'message_id': 'm$turns', 'thread_id': '665f1c2ab3e4d5f6a7b8c9d1', 'workflow': 'profile'};
        if (body.contains('agree')) {
          saved = true;
          return _json({
            ...base,
            'stage': 'saved',
            'reply_text': 'Your profile is saved.',
            'cards': [
              {'kind': 'profile', 'card': _card},
            ],
          });
        }
        if (body.contains('start')) {
          return _json({
            ...base,
            'stage': 'interview',
            'reply_text': 'What do you do on a normal day?',
            'reply_audio_url': 'http://srv/chat/audio/a1',
            'progress': {'asked': 1, 'max': 5},
          });
        }
        return _json({
          ...base,
          'stage': 'readback',
          'reply_text': 'You repair phones. Is this right?',
          'readback': 'You repair phones. Is this right?',
          'progress': {'asked': 2, 'max': 5},
        });
    }
    return _json({
      'error': {'code': 'not_found', 'message': 'no'},
    }, 404);
  }
}

Future<ProfileState> _state(_FakeServer server) async {
  SharedPreferences.setMockInitialValues({});
  final state = ProfileState(
    await SharedPreferences.getInstance(),
    api: KaabilApi(baseUrl: 'http://srv', client: MockClient(server.handle)),
  );
  await state.setLang('en');
  await state.restore();
  return state;
}

void main() {
  setUp(() => useWebFonts = false);

  testWidgets('a student logs in with a phone and the prototype code', (tester) async {
    final server = _FakeServer();
    final state = await _state(server);
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.enterText(find.byKey(const Key('phone')), '123');
    await tester.tap(find.byKey(const Key('login')));
    await tester.pump();
    expect(find.byKey(const Key('login-error')), findsOneWidget);

    await tester.enterText(find.byKey(const Key('phone')), '98000 00001');
    await tester.tap(find.byKey(const Key('login')));
    await tester.pumpAndSettle();
    expect(state.signedIn, isTrue);
    expect(find.byKey(const Key('know-me')), findsOneWidget, reason: 'no profile yet');
  });

  testWidgets('a demo login button logs in as that account', (tester) async {
    final server = _FakeServer();
    final state = await _state(server);
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.dragUntilVisible(
      find.byKey(const Key('demo-9000090001')),
      find.byType(ListView),
      const Offset(0, -200),
    );
    for (final phone in ['9800020004', '9000200001', '9000090001']) {
      expect(find.byKey(Key('demo-$phone')), findsOneWidget);
    }
    expect(find.byKey(const Key('demo-9000100001')), findsNothing, reason: 'no teacher login: mentors replaced teachers');
    await tester.ensureVisible(find.byKey(const Key('demo-9000000001')));
    await tester.tap(find.byKey(const Key('demo-9000000001')));
    await tester.pumpAndSettle();
    expect(server.loginPhone, '+919000000001');
    expect(state.signedIn, isTrue);
  });

  testWidgets('"Know me": question, answer, read-back, agree, card', (tester) async {
    final server = _FakeServer();
    final state = await _state(server);
    await state.login('+919800000001');
    final player = _SilentPlayer();
    await tester.pumpWidget(
      ProfileScope(
        state: state,
        child: MaterialApp(
          theme: profileTheme(),
          home: KnowMeScreen(player: player),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('What do you do on a normal day?'), findsOneWidget);
    expect(find.text('Question 1 / 5'), findsOneWidget);
    expect(player.played, ['http://srv/chat/audio/a1']);
    expect(player.unlocks, 1, reason: 'the player is unlocked before each send, inside the tap');

    await tester.tap(find.byKey(const Key('type')));
    await tester.pump();
    await tester.enterText(find.byKey(const Key('answer')), 'I help on the farm and repair phones.');
    await tester.tap(find.byKey(const Key('send')));
    await tester.pumpAndSettle();
    expect(find.text('I help on the farm and repair phones.'), findsOneWidget, reason: 'the answer stays in the chat');
    expect(find.byKey(const Key('agree')), findsOneWidget);

    await tester.tap(find.byKey(const Key('agree')));
    await tester.pumpAndSettle();
    expect(find.text('Your profile is saved.'), findsOneWidget);
    expect(state.profile?.card?.shareCode, 'K7Q2M9XA');

    await tester.tap(find.byKey(const Key('see-card')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('badge-waiting')), findsNothing, reason: 'no one checks the card');
    await tester.scrollUntilVisible(
      find.byKey(const Key('share-link')),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    final link = tester.widget<SelectableText>(find.byKey(const Key('share-link')));
    expect(link.data, 'http://srv/cards/K7Q2M9XA');
  });

  testWidgets('home shows the Kaabil Card, with no teacher check, once the profile is saved', (tester) async {
    final server = _FakeServer()..saved = true;
    final state = await _state(server);
    await state.login('+919800000001');
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();
    expect(find.text('Namaste, Rahul'), findsOneWidget);
    expect(find.byKey(const Key('know-me')), findsNothing);
    expect(find.byKey(const Key('my-profile')), findsOneWidget);
    expect(find.byKey(const Key('join-class')), findsNothing);

    await tester.tap(find.byKey(const Key('my-card')));
    await tester.pumpAndSettle();
    expect(find.text('Kaabil ID K7Q2M9XA'), findsOneWidget);
    expect(find.text('phone repair'), findsOneWidget);
  });

  testWidgets('Know me fits a narrow window', (tester) async {
    tester.view.physicalSize = const Size(150, 640);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final state = await _state(_FakeServer());
    await state.setLang('hi');
    await state.login('+919800000001');
    await tester.pumpWidget(
      ProfileScope(
        state: state,
        child: MaterialApp(
          theme: profileTheme(),
          home: KnowMeScreen(player: _SilentPlayer()),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    expect(find.byKey(const Key('progress-text')), findsOneWidget);
  });

  testWidgets('My studies: add class and place from the profile', (tester) async {
    tester.view.physicalSize = const Size(400, 1000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = _FakeServer()..saved = true;
    final state = await _state(server);
    await state.login('+919800000001');
    await tester.pumpWidget(
      ProfileScope(
        state: state,
        child: MaterialApp(theme: profileTheme(), home: const ProfileScreen()),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Not added yet'), findsOneWidget);

    await tester.tap(find.byKey(const Key('edit-studies')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('level-school')));
    await tester.pump();
    expect(find.byKey(const Key('course-name')), findsNothing, reason: 'school asks for the class, not a course');
    await tester.tap(find.byKey(const Key('class-10')));
    await tester.enterText(find.byKey(const Key('district')), 'Satara');
    await tester.enterText(find.byKey(const Key('state')), 'Maharashtra');
    await tester.ensureVisible(find.byKey(const Key('save-studies')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('save-studies')));
    await tester.pumpAndSettle();

    expect(server.requests, contains('PUT /profile/me/studies'));
    expect(server.studies, {
      'course_level': 'school',
      'class_level': 10,
      'course_name': null,
      'year_of_study': null,
      'district': 'Satara',
      'state': 'Maharashtra',
    });
    expect(find.text('Class 10'), findsOneWidget);
    expect(find.text('Satara, Maharashtra'), findsOneWidget);
    expect(state.profile?.card?.studies, 'Class 10');
  });

  testWidgets('the card follows the chosen language', (tester) async {
    final server = _FakeServer()..saved = true;
    final state = await _state(server);
    await state.login('+919800000001');
    await tester.pumpWidget(ProfileApp(state: state));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('my-card')));
    await tester.pumpAndSettle();
    expect(find.text('phone repair'), findsOneWidget);

    await state.setLang('hi');
    await tester.pumpAndSettle();
    expect(server.cardLang, 'hi', reason: 'the profile is fetched again with ?lang=hi');
    expect(find.text('फ़ोन ठीक करना'), findsOneWidget);
    expect(find.text('phone repair'), findsNothing);
  });
}
