import 'models.dart' show Json;

/// The employer sees processing state and the private transcript. The student feed contains
/// only confirmed details and the current student's own interest status.
class VillageJob {
  VillageJob.fromJson(Json json)
    : id = json['id'] as String,
      status = json['status'] as String? ?? 'published',
      details = Map.unmodifiable(json['details'] as Json),
      transcript = json['transcript'] as String? ?? '',
      note = json['note'] as String? ?? '',
      interested = json['interested'] == true,
      interestedCount = json['interested_count'] as int? ?? 0;

  final String id, status, transcript, note;
  final Json details;
  final bool interested;
  final int interestedCount;
}
