/// Fill any form (server: /forms, /documents, /me/form-details). English fillable PDFs for now.
///
/// The server reads the form's boxes, matches them to the student's details (the AI sees only the box
/// labels) and fills values from the profile and saved details; the app asks what is missing, shows a
/// preview, and opens the filled PDF through a short signed link.
library;

import 'models.dart' show Json;

DateTime _time(Object? v) => (v is String ? DateTime.tryParse(v) : null) ?? DateTime.fromMillisecondsSinceEpoch(0);

/// needs_answers, ready or filled.
enum FormStatus {
  needsAnswers,
  ready,
  filled;

  static FormStatus parse(Object? v) => switch (v) {
        'ready' => ready,
        'filled' => filled,
        _ => needsAnswers,
      };
}

class FormSummaryData {
  const FormSummaryData({required this.id, required this.title, required this.status, required this.createdAt});

  factory FormSummaryData.fromJson(Json j) => FormSummaryData(
        id: '${j['id']}',
        title: '${j['title'] ?? 'Form'}',
        status: FormStatus.parse(j['status']),
        createdAt: _time(j['created_at']),
      );

  final String id;
  final String title;
  final FormStatus status;
  final DateTime createdAt;
}

/// One box of the form. [value] is a String, a bool (tick box) or null (left blank).
class FormFieldData {
  const FormFieldData({
    required this.name,
    required this.label,
    required this.type,
    required this.options,
    required this.page,
    required this.required,
    this.key,
    this.value,
    this.source,
  });

  factory FormFieldData.fromJson(Json j) => FormFieldData(
        name: '${j['name']}',
        label: '${j['label'] ?? j['name']}',
        type: '${j['type'] ?? 'text'}',
        options: ((j['options'] as List?) ?? const []).map((e) => '$e').toList(),
        page: (j['page'] as num?)?.toInt() ?? 1,
        required: j['required'] == true,
        key: j['key'] as String?,
        value: j['value'] is bool || j['value'] is String ? j['value'] as Object : null,
        source: j['source'] as String?,
      );

  final String name;
  final String label;

  /// text, checkbox, radio or choice.
  final String type;
  final List<String> options;
  final int page;
  final bool required;

  /// The detail this box was matched to; null = left for the student.
  final String? key;
  final Object? value;

  /// profile, details, you or worked_out.
  final String? source;

  bool get isTick => type == 'checkbox';
  String get shown => value is bool ? ((value as bool) ? 'Ticked' : 'Not ticked') : '${value ?? ''}';
}

/// One question for a missing detail. [kind] is text, date, number, phone, email, pin or choice.
class FormQuestionData {
  const FormQuestionData({
    required this.key,
    required this.question,
    required this.kind,
    required this.choices,
    required this.fields,
  });

  factory FormQuestionData.fromJson(Json j) => FormQuestionData(
        key: '${j['key']}',
        question: '${j['question']}',
        kind: '${j['kind'] ?? 'text'}',
        choices: ((j['choices'] as List?) ?? const []).map((e) => '$e').toList(),
        fields: (j['fields'] as num?)?.toInt() ?? 1,
      );

  final String key;
  final String question;
  final String kind;
  final List<String> choices;
  final int fields;
}

class FormData {
  const FormData({
    required this.id,
    required this.title,
    required this.status,
    required this.matchedBy,
    required this.fields,
    required this.missing,
    required this.documentIds,
    required this.hasPdf,
  });

  factory FormData.fromJson(Json j) => FormData(
        id: '${j['id']}',
        title: '${j['title'] ?? 'Form'}',
        status: FormStatus.parse(j['status']),
        matchedBy: '${j['matched_by'] ?? 'keywords'}',
        fields: ((j['fields'] as List?) ?? const []).map((e) => FormFieldData.fromJson(e as Json)).toList(),
        missing: ((j['missing'] as List?) ?? const []).map((e) => FormQuestionData.fromJson(e as Json)).toList(),
        documentIds: ((j['document_ids'] as List?) ?? const []).map((e) => '$e').toList(),
        hasPdf: j['has_pdf'] == true,
      );

  final String id;
  final String title;
  final FormStatus status;

  /// ai or keywords.
  final String matchedBy;
  final List<FormFieldData> fields;
  final List<FormQuestionData> missing;
  final List<String> documentIds;
  final bool hasPdf;

  int get filledCount => fields.where((f) => f.value != null && f.value != '').length;
}

class StudentDocumentData {
  const StudentDocumentData({
    required this.id,
    required this.type,
    required this.title,
    required this.contentType,
    required this.size,
  });

  factory StudentDocumentData.fromJson(Json j) => StudentDocumentData(
        id: '${j['id']}',
        type: '${j['type'] ?? 'other'}',
        title: '${j['title'] ?? ''}',
        contentType: '${j['content_type'] ?? ''}',
        size: (j['size'] as num?)?.toInt() ?? 0,
      );

  final String id;
  final String type;
  final String title;
  final String contentType;
  final int size;
}

/// What a student can upload as a document, with plain labels.
const documentTypes = <String, String>{
  'marksheet': 'Marksheet',
  'income': 'Income certificate',
  'caste': 'Caste certificate',
  'domicile': 'Domicile certificate',
  'bank': 'Bank passbook',
  'photo': 'Photo',
  'aadhaar': 'Aadhaar card',
  'id': 'Other ID card',
  'other': 'Other',
};
