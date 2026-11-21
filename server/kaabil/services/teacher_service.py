"""Teacher view: the teacher's classes, the profiles they check, and alerts about their students.

A teacher only ever sees students in their own classes (Teacher Helper guardrail).
"""

from __future__ import annotations

from kaabil.core.http import ApiError
from kaabil.dto.teacher import (
    AlertOut,
    ClassIn,
    ClassOut,
    MoneyCounts,
    PathBrief,
    ProfileReviewOut,
    ProfileVerifyIn,
    SchemeBrief,
    StudentDetailOut,
    StudentOut,
)
from kaabil.models import Alert, CareerPlan, EligibilityCheck, Profile, SchoolClass, User
from kaabil.repositories.alert_repository import AlertRepository
from kaabil.repositories.career_repository import CareerRepository
from kaabil.repositories.class_repository import ClassRepository
from kaabil.repositories.mongo import Db
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.repositories.scheme_repository import SchemeRepository
from kaabil.shared.domain import Studies


def student_name(user: User | None, profile: Profile | None = None) -> str:
    if user is not None and user.name.strip():
        return user.name
    if profile is not None and profile.card is not None and profile.card.first_name:
        return profile.card.first_name
    return f"Student ...{user.phone_last4}" if user is not None else "Student"


class TeacherService:
    def __init__(
        self,
        classes: ClassRepository,
        profiles: ProfileRepository,
        alerts: AlertRepository,
        careers: CareerRepository,
        schemes: SchemeRepository,
    ) -> None:
        self._classes = classes
        self._profiles = profiles
        self._alerts = alerts
        self._careers = careers
        self._schemes = schemes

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

    # ------------------------------------------------------------ students

    @staticmethod
    def _alert_out(a: Alert, students: dict[str, User]) -> AlertOut:
        return AlertOut(
            id=a.id,
            kind=a.kind,
            student_id=a.student_id,
            student_name=student_name(students.get(a.student_id)),
            detail=a.detail,
            created_at=a.created_at,
        )

    async def _student(
        self,
        user: User,
        classes: dict[str, SchoolClass],
        alerts: list[Alert],
    ) -> tuple[StudentOut, Profile | None, CareerPlan | None, EligibilityCheck | None]:
        profile = await self._profiles.get(user.id)
        plan = await self._careers.plan(user.id)
        check = await self._schemes.latest(user.id)
        money = None
        if check is not None:
            money = MoneyCounts(
                eligible=sum(r.status == "eligible" for r in check.results),
                not_sure=sum(r.status == "not_sure" for r in check.results),
                not_eligible=sum(r.status == "not_eligible" for r in check.results),
            )
        school_class = classes.get(user.class_id or "")
        studies = Studies.from_facts(profile.facts) if profile else Studies()
        out = StudentOut(
            student_id=user.id,
            name=student_name(user, profile),
            phone_last4=user.phone_last4,
            class_id=school_class.id if school_class else (user.class_id or ""),
            class_name=school_class.name if school_class else "",
            studies=studies,
            studies_label=studies.label(),
            place=studies.place(),
            know_me=profile.status if profile else "not_started",
            path_count=len(plan.cards) if plan else 0,
            top_paths=[c.title for c in plan.cards[:3]] if plan else [],
            money=money,
            open_alerts=sum(a.student_id == user.id for a in alerts),
            signed_up_at=user.created_at,
        )
        return out, profile, plan, check

    async def students(self, teacher_id: str, class_id: str | None = None) -> list[StudentOut]:
        """Every student in the teacher's classes (or one class), newest first."""
        students, classes = await self._students(teacher_id)
        if class_id is not None and class_id not in classes:
            raise ApiError(404, "class_not_found", "This is not one of your classes")
        alerts = await self._alerts.open_for(teacher_id)
        chosen = [u for u in students.values() if class_id is None or u.class_id == class_id]
        chosen.sort(key=lambda u: u.created_at, reverse=True)
        return [(await self._student(u, classes, alerts))[0] for u in chosen]

    async def student(self, teacher_id: str, student_id: str) -> StudentDetailOut:
        """One student of this teacher: profile, paths, scholarship statuses and open alerts."""
        students, classes = await self._students(teacher_id)
        user = students.get(student_id)
        if user is None:
            raise ApiError(404, "student_not_found", "This student is not in your classes")
        alerts = await self._alerts.open_for(teacher_id)
        out, profile, plan, check = await self._student(user, classes, alerts)
        return StudentDetailOut(
            **out.model_dump(),
            fields=profile.fields if profile else None,
            card=profile.card if profile else None,
            teacher_note=profile.teacher_note if profile else None,
            verified_at=profile.verified_at if profile else None,
            paths=[PathBrief(career_id=c.career_id, title=c.title, fit=c.fit) for c in plan.cards]
            if plan
            else [],
            plan_made_at=plan.updated_at if plan else None,
            schemes=[
                SchemeBrief(
                    scheme_id=r.scheme_id,
                    short_name=r.short_name or r.scheme_name,
                    status=r.status,
                    needs_teacher_check=r.needs_teacher_check,
                )
                for r in check.results
            ]
            if check
            else [],
            money_checked_at=check.updated_at if check else None,
            alerts=[self._alert_out(a, students) for a in alerts if a.student_id == student_id],
        )

    # ------------------------------------------------------------ alerts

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
    return TeacherService(
        ClassRepository(db),
        ProfileRepository(db),
        AlertRepository(db),
        CareerRepository(db),
        SchemeRepository(db),
    )
