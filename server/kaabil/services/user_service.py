"""The logged-in person's own account: read it, change it, record consent."""

from __future__ import annotations

from typing import Any

from kaabil.core.http import ApiError
from kaabil.dto.auth import ConsentIn, UserOut, UserUpdate
from kaabil.models import User
from kaabil.repositories.mongo import Db
from kaabil.repositories.user_repository import UserRepository
from kaabil.shared.common import utcnow


def to_out(user: User) -> UserOut:
    year = utcnow().year
    return UserOut(
        id=user.id,
        role=user.role,
        partner_type=user.partner_type,
        name=user.name,
        lang=user.lang,
        place=user.place,
        class_id=user.class_id,
        phone_last4=user.phone_last4,
        is_minor=user.birth_year is None or year - user.birth_year < 18,
        consent_at=user.consent_at,
        sensitive_consent_at=user.sensitive_consent_at,
    )


class UserService:
    def __init__(self, users: UserRepository) -> None:
        self._users = users

    async def _changed(self, user_id: str, changes: dict[str, Any]) -> UserOut:
        user = await self._users.update(user_id, changes) if changes else await self._users.get(user_id)
        if user is None:
            raise ApiError(404, "not_found", "Account not found")
        return to_out(user)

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
    return UserService(UserRepository(db))
