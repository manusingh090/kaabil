"""Alerts about a student for their mentors: the student sounded upset, a scholarship check needs a person,
or a Village Mission photo waits to be signed.

Until 2026-11-28 these went to the student's class teacher (`alerts` collection). The mentor view replaced
the teacher view, so they now reach every mentor whose cohort the student is a member of, as in-app
notifications (`notifications` collection, words in `shared/notification_texts.py`). Each alert is stored
once per mentor and subject, so a retried chat turn never alerts twice. An alert never breaks the student's
turn: a failure is logged and dropped.
"""

from __future__ import annotations

import logging
from typing import Literal

from kaabil.repositories.mentor_repository import MentorRepository
from kaabil.repositories.mongo import Db
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.notification_service import NotificationService, make_notification_service

log = logging.getLogger(__name__)

MentorAlertKind = Literal["distress", "eligibility_check", "mission_to_sign"]


class MentorAlerts:
    def __init__(
        self, mentors: MentorRepository, users: UserRepository, notifications: NotificationService | None
    ) -> None:
        self._mentors = mentors
        self._users = users
        self._notifications = notifications

    async def mentors_of(self, student_id: str) -> list[str]:
        """The student's mentors, the first cohort joined first (that mentor signs their missions)."""
        return await self._mentors.mentors_of(student_id)

    async def main_mentor(self, student_id: str) -> str | None:
        found = await self.mentors_of(student_id)
        return found[0] if found else None

    async def alert(
        self,
        student_id: str,
        kind: MentorAlertKind,
        ref_id: str,
        *,
        to: list[str] | None = None,
        values: dict[str, str | int] | None = None,
    ) -> int:
        """Tell the student's mentors (or only `to`). Returns how many were told; 0 with no mentor."""
        if self._notifications is None:
            return 0
        mentor_ids = to if to is not None else await self.mentors_of(student_id)
        if not mentor_ids:
            return 0
        student = await self._users.get(student_id)
        name = (student.name.strip() if student else "") or "A student"
        told = 0
        for mentor_id in mentor_ids:
            try:
                await self._notifications.notify(
                    key=f"{kind}:{mentor_id}:{ref_id}",
                    kind=kind,
                    channel="in_app",
                    text_key=f"mentor.{kind}",
                    values={"name": name, "student_id": student_id, **(values or {})},
                    user_id=mentor_id,
                )
                told += 1
            except Exception as ex:  # an alert must never break the student's turn
                log.warning("Mentor alert not stored: %s", type(ex).__name__)
        return told


def make_mentor_alerts(db: Db, notifications: NotificationService | None = None) -> MentorAlerts:
    return MentorAlerts(
        MentorRepository(db), UserRepository(db), notifications or make_notification_service(db)
    )
