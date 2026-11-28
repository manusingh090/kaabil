/// Mentor modules (server/openapi.json, tag "mentor modules"): short courses a mentor writes and sells.
/// Payment is simulated in the prototype: a purchase records the split, nothing is charged.
library;

import 'mentors.dart' show MentorBriefData;
import 'models.dart' show Json;

DateTime? _date(Object? v) => v is String ? DateTime.tryParse(v) : null;
List<String> _strings(Object? v) => ((v as List?) ?? const []).map((e) => '$e').toList();

/// One lesson. [body] is null until the student has the module (bought, or free).
class LessonData {
  const LessonData({required this.title, this.body, this.link});

  factory LessonData.fromJson(Json j) => LessonData(
        title: (j['title'] as String?) ?? '',
        body: j['body'] as String?,
        link: j['link'] as String?,
      );

  final String title;
  final String? body;
  final String? link;

  bool get locked => body == null;

  Json toJson() => {'title': title, 'body': body ?? '', if (link != null && link!.isNotEmpty) 'link': link};
}

class ModuleData {
  const ModuleData({
    required this.id,
    required this.title,
    required this.about,
    required this.careerIds,
    required this.careerTitles,
    required this.lang,
    required this.price,
    required this.lessons,
    required this.owned,
    required this.active,
    this.mentor,
    this.fitsYourPlan = false,
    this.sales = 0,
    this.earned = 0,
  });

  factory ModuleData.fromJson(Json j) => ModuleData(
        id: j['id'] as String,
        title: (j['title'] as String?) ?? '',
        about: (j['about'] as String?) ?? '',
        careerIds: _strings(j['career_ids']),
        careerTitles: _strings(j['career_titles']),
        lang: (j['lang'] as String?) ?? 'hi',
        price: (j['price'] as int?) ?? 0,
        mentor: j['mentor'] is Json ? MentorBriefData.fromJson(j['mentor'] as Json) : null,
        lessons: ((j['lessons'] as List?) ?? const []).cast<Json>().map(LessonData.fromJson).toList(),
        owned: (j['owned'] as bool?) ?? false,
        active: (j['active'] as bool?) ?? true,
        fitsYourPlan: (j['fits_your_plan'] as bool?) ?? false,
        sales: (j['sales'] as int?) ?? 0,
        earned: (j['earned'] as int?) ?? 0,
      );

  final String id;
  final String title;
  final String about;
  final List<String> careerIds;
  final List<String> careerTitles;
  final String lang;

  /// Whole rupees; 0 is free.
  final int price;
  final MentorBriefData? mentor;
  final List<LessonData> lessons;

  /// The student has it: bought, or free.
  final bool owned;
  final bool active;
  final bool fitsYourPlan;

  /// Mentor's own modules only: how many sold and the mentor's share (simulated payments).
  final int sales;
  final int earned;

  bool get free => price == 0;
}

class SaleData {
  const SaleData({
    required this.moduleId,
    required this.moduleTitle,
    required this.studentName,
    required this.price,
    required this.mentorRupees,
    this.createdAt,
  });

  factory SaleData.fromJson(Json j) => SaleData(
        moduleId: j['module_id'] as String,
        moduleTitle: (j['module_title'] as String?) ?? '',
        studentName: (j['student_name'] as String?) ?? '',
        price: (j['price'] as int?) ?? 0,
        mentorRupees: (j['mentor_rupees'] as int?) ?? 0,
        createdAt: _date(j['created_at']),
      );

  final String moduleId;
  final String moduleTitle;
  final String studentName;
  final int price;
  final int mentorRupees;
  final DateTime? createdAt;
}

/// `GET /mentor/modules`.
class MentorModulesData {
  const MentorModulesData({required this.modules, required this.sales, required this.earned, this.kaabilSharePercent = 20});

  factory MentorModulesData.fromJson(Json j) => MentorModulesData(
        modules: ((j['modules'] as List?) ?? const []).cast<Json>().map(ModuleData.fromJson).toList(),
        sales: ((j['sales'] as List?) ?? const []).cast<Json>().map(SaleData.fromJson).toList(),
        earned: (j['earned'] as int?) ?? 0,
        kaabilSharePercent: (j['kaabil_share_percent'] as int?) ?? 20,
      );

  final List<ModuleData> modules;
  final List<SaleData> sales;
  final int earned;
  final int kaabilSharePercent;
}

/// `POST /modules/{id}/buy`.
class PurchaseData {
  const PurchaseData({required this.module, required this.price, required this.note});

  factory PurchaseData.fromJson(Json j) => PurchaseData(
        module: ModuleData.fromJson(j['module'] as Json),
        price: (j['price'] as int?) ?? 0,
        note: (j['note'] as String?) ?? '',
      );

  final ModuleData module;
  final int price;
  final String note;
}
