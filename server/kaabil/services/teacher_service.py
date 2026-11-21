"""Teacher view: the teacher's classes, the profiles they check, and alerts about their students.

A teacher only ever sees students in their own classes (Teacher Helper guardrail).
"""

from __future__ import annotations

from kaabil.core.http import ApiError
from kaabil.dto.teacher import AlertOut, ClassIn, ClassOut, ProfileReviewOut, ProfileVerifyIn
from kaabil.models import Profile, SchoolClass, User
from kaabil.repositories.alert_repository import AlertRepository
from kaabil.repositories.class_repository import ClassRepository
from kaabil.repositories.mongo import Db
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.shared.domain import Studies


def student_name(user: User | None, profile: Profile | None = None) -> str:
    if user is not None and user.name.strip():
        return user.name
    if profile is not None and profile.card is not None and profile.card.first_name:
        return profile.card.first_name
    return f"Student ...{user.phone_last4}" if user is not None else "Student"


class TeacherService:
    def __init__(
        self, classes: ClassRepository, profiles: ProfileRepository, alerts: AlertRepository
    ) -> None:
        self._classes = classes
        self._profiles = profiles
        self._alerts = alerts

    async def _class_out(self, school_class: SchoolClass) -> ClassOut:
        return ClassOut(
            id=school_class.id,
            name=school_class.name,
            institution=school_class.institution,
            join_code=school_class.join_code,
            student_count=await self._classes.student_count(school_class.id),
        )

    async def create_class(self, teacher_id: str, body: ClassIn) -> ClassOut:
        name, institution = body.name.strip(), body.institution.strip()
        if not name or not institution:
            raise ApiError(422, "invalid_class", "Give the class a name and the school or college")
        return await self._class_out(await self._classes.create(teacher_id, name, institution))

    async def classes(self, teacher_id: str) -> list[ClassOut]:
        return [await self._class_out(c) for c in await self._classes.of_teacher(teacher_id)]

    async def _students(self, teacher_id: str) -> tuple[dict[str, User], dict[str, SchoolClass]]:
        """The teacher's students by id, and their classes by id."""
        classes = {c.id: c for c in await self._classes.of_teacher(teacher_id)}
        students = {u.id: u for u in await self._classes.students(list(classes))}
        return students, classes

    def _review(
        self, profile: Profile, user: User | None, classes: dict[str, SchoolClass]
    ) -> ProfileReviewOut:
        school_class = classes.get(user.class_id) if user and user.class_id else None
        return ProfileReviewOut(
            student_id=profile.student_id,
            name=student_name(user, profile),
            class_name=school_class.name if school_class else "",
            fields=profile.fields,
            studies=Studies.from_facts(profile.facts),
            status=profile.status,
            card=profile.card,
            teacher_note=profile.teacher_note,
            verified_at=profile.verified_at,
            updated_at=profile.updated_at,
        )

    async def profiles_to_check(self, teacher_id: str) -> list[ProfileReviewOut]:
        students, classes = await self._students(teacher_id)
        waiting = await self._profiles.waiting_for_check(list(students))
        return [self._review(p, students.get(p.student_id), classes) for p in waiting]

    async def decide(self, teacher_id: str, student_id: str, body: ProfileVerifyIn) -> ProfileReviewOut:
        students, classes = await self._students(teacher_id)
        if student_id not in students:
            raise ApiError(404, "student_not_found", "This student is not in your classes")
        verify = body.decision == "verify"
        note = (body.note or "").strip() or None
        if not verify and note is None:
            raise ApiError(422, "note_needed", "Tell the student what to change")
        profile = await self._profiles.teacher_decision(student_id, teacher_id, verify, note)
        if profile is None:
            raise ApiError(409, "not_waiting", "This profile is not waiting for a check any more")
        await self._alerts.close_kind(teacher_id, student_id, "profile_to_verify")
        return self._review(profile, students[student_id], classes)

    async def alerts(self, teacher_id: str) -> list[AlertOut]:
        students, _ = await self._students(teacher_id)
        return [
            AlertOut(
                id=a.id,
                kind=a.kind,
                student_id=a.student_id,
                student_name=student_name(students.get(a.student_id)),
                detail=a.detail,
                created_at=a.created_at,
            )
            # Only students still in the teacher's classes; one who moved away belongs to the new teacher.
            for a in await self._alerts.open_for(teacher_id)
            if a.student_id in students
        ]

    async def close_alert(self, teacher_id: str, alert_id: str) -> AlertOut:
        alert = await self._alerts.close(teacher_id, alert_id)
        if alert is None:
            raise ApiError(404, "alert_not_found", "No such alert")
        students, _ = await self._students(teacher_id)
        return AlertOut(
            id=alert.id,
            kind=alert.kind,
            student_id=alert.student_id,
            student_name=student_name(students.get(alert.student_id)),
            detail=alert.detail,
            created_at=alert.created_at,
        )


def make_teacher_service(db: Db) -> TeacherService:
    return TeacherService(ClassRepository(db), ProfileRepository(db), AlertRepository(db))
