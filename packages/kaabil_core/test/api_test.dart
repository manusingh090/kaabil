import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:test/test.dart';

void main() {
  group('KaabilApi', () {
    test('sends bearer token and decodes typed results', () async {
      late http.Request seen;
      final api = KaabilApi(
        baseUrl: 'http://srv/',
        token: 'T',
        client: MockClient((req) async {
          seen = req;
          return http.Response(
              jsonEncode([
                {'id': 'm1', 'posted_by': 'p', 'title': 'Tank', 'steps': ['a'], 'pay_inr': 150, 'district': 'Pune',
                 'status': 'open', 'created_at': '2026-11-07T10:00:00Z', 'attempts': 2, 'approved': 1}
              ]),
              200);
        }),
      );
      final missions = await api.partnerMissions();
      expect(seen.url.toString(), 'http://srv/partner/missions');
      expect(seen.headers['Authorization'], 'Bearer T');
      expect(missions.single.title, 'Tank');
      expect(missions.single.attempts, 2);
      expect(missions.single.createdAt, DateTime.utc(2026, 11, 7, 10));
    });

    test('maps server errors, validation errors and network failures', () async {
      Future<ApiException> errorFor(http.Response r) async {
        final api = KaabilApi(baseUrl: 'http://srv', client: MockClient((_) async => r));
        try {
          await api.verifyOtp('9', '1', create: false);
        } on ApiException catch (e) {
          return e;
        }
        throw StateError('expected ApiException');
      }

      final noAccount = await errorFor(http.Response(jsonEncode({'error': {'code': 'no_account', 'message': 'No account'}}), 404));
      expect((noAccount.status, noAccount.code, noAccount.message), (404, 'no_account', 'No account'));

      final invalid = await errorFor(http.Response(jsonEncode({'detail': [{'loc': ['body', 'phone'], 'msg': 'Field required'}]}), 422));
      expect((invalid.code, invalid.message), ('validation_error', 'phone: Field required'));

      final api = KaabilApi(baseUrl: 'http://srv', client: MockClient((_) async => throw Exception('down')));
      await expectLater(api.health(), throwsA(isA<ApiException>().having((e) => e.isNetwork, 'isNetwork', true)));
    });

    test('user capabilities and partner type labels', () {
      final ngo = UserInfo.fromJson({'id': 'u', 'role': 'partner', 'partner_type': 'ngo', 'capabilities': ['outreach_camp', 'post_missions']});
      expect(ngo.can(Caps.outreachCamp), isTrue);
      expect(ngo.can(Caps.talentPool), isFalse);
      expect(ngo.kindLabel, 'NGO');
      expect(UserInfo.fromJson(ngo.toJson()).capabilities, ngo.capabilities);
      expect(UserInfo.fromJson({'id': 'a', 'role': 'admin'}).kindLabel, 'District admin');
    });

    test('mission draft serializes the contract field names', () {
      final json = MissionDraft(title: 't', district: 'Pune', steps: ['x'], skillId: 's', payInr: 10).toJson();
      expect(json, {'title': 't', 'district': 'Pune', 'description': '', 'steps': ['x'], 'skill_id': 's', 'pay_inr': 10});
    });
  });

  group('format', () {
    test('formatInr uses Indian grouping', () {
      expect(formatInr(0), '₹0');
      expect(formatInr(999), '₹999');
      expect(formatInr(12000), '₹12,000');
      expect(formatInr(1234567), '₹12,34,567');
      expect(formatInr(-150), '-₹150');
      expect(formatInr(null), '—');
    });

    test('dates and labels', () {
      expect(formatDate(DateTime(2026, 11, 7)), '7 Nov 2026');
      expect(daysUntil(DateTime(2026, 11, 10), from: DateTime(2026, 11, 7, 23)), 3);
      expect(humanize('family_income'), 'Family income');
    });
  });
}
