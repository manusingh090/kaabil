/// In-app alerts (server/openapi.json, tag "notifications"): deadlines, new Village Missions, mentor
/// messages and more. Shown when the student opens the app; there is no push to the phone.
/// The server writes [NoticeData.text] in the reader's language and says which screen a tap opens.
library;

import 'models.dart' show Json;

/// The screen a tap opens: scheme, mission, conversation, cohort, card, mentors, student, missions_to_sign or
/// modules; [id] says which one.
class NoticeTarget {
  const NoticeTarget({required this.screen, this.id});

  factory NoticeTarget.fromJson(Json j) => NoticeTarget(screen: j['screen'] as String, id: j['id'] as String?);

  final String screen;
  final String? id;
}

class NoticeData {
  const NoticeData({
    required this.id,
    required this.kind,
    required this.text,
    required this.status,
    required this.createdAt,
    this.target,
    this.readAt,
  });

  factory NoticeData.fromJson(Json j) => NoticeData(
        id: j['id'] as String,
        kind: (j['kind'] as String?) ?? '',
        text: (j['text'] as String?) ?? '',
        status: (j['status'] as String?) ?? 'sent',
        createdAt: DateTime.tryParse('${j['created_at']}') ?? DateTime.now(),
        target: j['target'] is Map ? NoticeTarget.fromJson((j['target'] as Map).cast<String, dynamic>()) : null,
        readAt: j['read_at'] is String ? DateTime.tryParse(j['read_at'] as String) : null,
      );

  final String id;

  /// deadline, mission, mentor_reply, cohort_join, endorsement, referral...
  final String kind;
  final String text;
  final String status;
  final DateTime createdAt;
  final NoticeTarget? target;
  final DateTime? readAt;

  bool get unread => readAt == null;
}

class NoticePage {
  const NoticePage({required this.items, this.nextBefore});

  factory NoticePage.fromJson(Json j) => NoticePage(
        items: ((j['items'] as List?) ?? const [])
            .map((e) => NoticeData.fromJson((e as Map).cast<String, dynamic>()))
            .toList(),
        nextBefore: j['next_before'] as String?,
      );

  /// Newest first.
  final List<NoticeData> items;

  /// Pass as `before` for older alerts; null on the last page.
  final String? nextBefore;
}
