// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/state.dart';
import '../../app/theme.dart';

/// Where a mission stands for this student: open, accepted, saved on phone, waiting for the teacher, paid, or redo.
enum MissionStage { open, accepted, saved, checking, paid, redo }

MissionStage stageOf(AppState app, Mission m, List<Attempt> attempts) {
  if (app.outbox.attemptFor(m.id) != null) return MissionStage.saved;
  final mine = attempts.where((a) => a.missionId == m.id).toList()
    ..sort((a, b) => (b.createdAt ?? DateTime(0)).compareTo(a.createdAt ?? DateTime(0)));
  if (mine.isNotEmpty) {
    return switch (mine.first.teacherStatus) {
      'approved' => MissionStage.paid,
      'rejected' => MissionStage.redo,
      _ => MissionStage.checking,
    };
  }
  return app.acceptedMissions.contains(m.id) ? MissionStage.accepted : MissionStage.open;
}

Attempt? latestAttempt(Mission m, List<Attempt> attempts) {
  final mine = attempts.where((a) => a.missionId == m.id).toList()
    ..sort((a, b) => (b.createdAt ?? DateTime(0)).compareTo(a.createdAt ?? DateTime(0)));
  return mine.firstOrNull;
}

/// Four-step bar: taken, done, teacher check, paid. Each step has a word, not only a colour.
class StageBar extends StatelessWidget {
  const StageBar({super.key, required this.stage});

  final MissionStage stage;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final labels = [
      app.t('लिया', 'Taken'),
      app.t('पूरा किया', 'Done'),
      app.t('शिक्षक जाँच', 'Teacher check'),
      app.t('पैसा मिला', 'Paid'),
    ];
    // 0 = grey, 1 = green, 2 = amber (current), 3 = red
    final states = switch (stage) {
      MissionStage.open => [0, 0, 0, 0],
      MissionStage.accepted => [1, 2, 0, 0],
      MissionStage.saved => [1, 2, 0, 0],
      MissionStage.checking => [1, 1, 2, 0],
      MissionStage.paid => [1, 1, 1, 1],
      MissionStage.redo => [1, 1, 3, 0],
    };
    return Row(
      children: [
        for (var i = 0; i < 4; i++) ...[
          if (i > 0) const SizedBox(width: 4),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  height: 6,
                  decoration: BoxDecoration(
                    color: [K.line, K.green, K.saffron, K.red][states[i]],
                    borderRadius: BorderRadius.circular(3),
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  i == 2 && stage == MissionStage.redo ? app.t('फिर से करो', 'Redo') : labels[i],
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: states[i] == 2 || states[i] == 3 ? FontWeight.w700 : FontWeight.w600,
                    color: [K.muted, K.greenInk, K.amber, K.red][states[i]],
                  ),
                ),
              ],
            ),
          ),
        ],
      ],
    );
  }
}
