"""The logged-in person's own account: read it, change it, record consent."""

from __future__ import annotations

from typing import Any

from kaabil.core.http import ApiError
from kaabil.dto.auth import ClassInfo, ConsentIn, JoinClassIn, UserOut, UserUpdate
from kaabil.models import Alert, SchoolClass, User
from kaabil.repositories.alert_repository import AlertRepository
from kaabil.repositories.class_repository import ClassRepository
from kaabil.repositories.mongo import Db
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.chat_service import stable_id
from kaabil.shared.common import utcnow


def to_out(user: User, school_class: SchoolClass | None = None) -> UserOut:
    year = utcnow().year
    return UserOut(
        id=user.id,
        role=user.role,
        partner_type=user.partner_type,
        name=user.name,
        lang=user.lang,
        place=user.place,
        class_id=user.class_id,
        school_class=ClassInfo(name=school_class.name, institution=school_class.institution)
        if school_class
        else None,
        phone_last4=user.phone_last4,
        is_minor=user.birth_year is None or year - user.birth_year < 18,
        consent_at=user.consent_at,
        sensitive_consent_at=user.sensitive_consent_at,
    )


class UserService:
    def __init__(
        self,
        users: UserRepository,
        classes: ClassRepository,
        profiles: ProfileRepository,
        alerts: AlertRepository,
    ) -> None:
        self._users = users
        self._classes = classes
        self._profiles = profiles
        self._alerts = alerts

    async def out(self, user: User) -> UserOut:
        school_class = await self._classes.get(user.class_id) if user.class_id else None
        return to_out(user, school_class)

    async def _changed(self, user_id: str, changes: dict[str, Any]) -> UserOut:
        user = await self._users.update(user_id, changes) if changes else await self._users.get(user_id)
        if user is None:
            raise ApiError(404, "not_found", "Account not found")
        return await self.out(user)

    async def join_class(self, user_id: str, body: JoinClassIn) -> UserOut:
        """Join (or move to) the class with this code. A profile already waiting for a check is sent
        to the new teacher, since alerts only reach a teacher once the student is in their class."""
        school_class = await self._classes.by_code(body.join_code)
        if school_class is None:
            raise ApiError(404, "class_not_found", "No class has this code. Check it with your teacher.")
        user = await self._users.get(user_id)
        if user is None:
            raise ApiError(404, "not_found", "Account not found")
        if user.class_id == school_class.id:
            return await self.out(user)
        out = await self._changed(user_id, {"class_id": school_class.id})
        profile = await self._profiles.get(user_id)
        if profile is not None and profile.status == "waiting_teacher":
            await self._alerts.add(
                Alert(
                    id=stable_id("alert", user_id, school_class.id, "profile_to_verify"),
                    teacher_id=school_class.teacher_id,
                    student_id=user_id,
                    kind="profile_to_verify",
                    detail="A profile is ready to verify.",
                    ref_id=profile.id,
                )
            )
        return out

    async def get(self, user_id: str) -> UserOut:
        return await self._changed(user_id, {})

    async def update(self, user_id: str, body: UserUpdate) -> UserOut:
        return await self._changed(user_id, body.model_dump(exclude_unset=True, mode="python"))

    async def consent(self, user_id: str, body: ConsentIn) -> UserOut:
        now = utcnow()
        changes: dict[str, Any] = (
            {"sensitive_consent_at": now} if body.kind == "sensitive_facts" else {"consent_at": now}
        )
        if body.granted_by == "guardian":
            changes["guardian_consent"] = True
        return await self._changed(user_id, changes)


def make_user_service(db: Db) -> UserService:
    return UserService(UserRepository(db), ClassRepository(db), ProfileRepository(db), AlertRepository(db))
