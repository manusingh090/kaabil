"""Login for prototyping: a phone number and a fixed code, then a token.

- The code is DEV_OTP ("1234" by default); no SMS is sent.
- A phone that already has an account logs in with that account's role (teachers, partners and
  mentors are added with scripts/seed_users.py). A new phone becomes a student.
- The token is a JWT (HS256) holding the user id; the role is always read fresh from the database.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime, timedelta

import jwt

from kaabil.core.config import Settings
from kaabil.core.http import ApiError
from kaabil.models import User
from kaabil.repositories.mongo import Db, new_id
from kaabil.repositories.user_repository import UserRepository
from kaabil.shared.common import Lang, Role, utcnow

ALGORITHM = "HS256"


@dataclass(frozen=True)
class Principal:
    """Who is calling: what controllers pass to services."""

    id: str
    role: Role


def hash_phone(phone: str, salt: str) -> str:
    return hmac.new(salt.encode(), phone.encode(), hashlib.sha256).hexdigest()


def unauthorized(message: str = "Log in again") -> ApiError:
    return ApiError(401, "unauthorized", message)


class AuthService:
    def __init__(self, users: UserRepository, settings: Settings) -> None:
        self._users = users
        self._settings = settings

    async def verify(self, phone: str, code: str, lang: Lang) -> tuple[User, bool]:
        """Check the code; return the account (created as a student when the phone is new) and is_new."""
        if not self._settings.dev_otp:
            raise ApiError(503, "login_unavailable", "Login by code is not set up on this server")
        if not hmac.compare_digest(code, self._settings.dev_otp):
            raise ApiError(401, "wrong_code", "That code is not right")
        phone_hash = hash_phone(phone, self._settings.phone_salt)
        user = await self._users.by_phone_hash(phone_hash)
        if user is None:
            user = User.model_validate(
                {
                    "_id": new_id(),
                    "role": "student",
                    "phone_hash": phone_hash,
                    "phone_last4": phone[-4:],
                    "phone": phone,
                    "lang": lang,
                }
            )
            return await self._users.insert(user), True
        if user.disabled:
            raise ApiError(403, "account_disabled", "This account is turned off")
        if user.phone != phone:  # accounts made before numbers were kept, or seeded without one
            user = await self._users.update(user.id, {"phone": phone}) or user
        return user, False

    def issue_token(self, user: User) -> tuple[str, datetime]:
        expires_at = utcnow() + timedelta(hours=self._settings.token_hours)
        token = jwt.encode(
            {"sub": user.id, "exp": expires_at}, self._settings.jwt_secret, algorithm=ALGORITHM
        )
        return token, expires_at

    async def principal(self, token: str) -> Principal:
        try:
            claims = jwt.decode(
                token, self._settings.jwt_secret, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]}
            )
        except jwt.ExpiredSignatureError as ex:
            raise unauthorized("Your login has expired; log in again") from ex
        except jwt.InvalidTokenError as ex:
            raise unauthorized() from ex
        user = await self._users.get(str(claims["sub"]))
        if user is None or user.disabled:
            raise unauthorized()
        return Principal(id=user.id, role=user.role)


def make_auth_service(db: Db, settings: Settings) -> AuthService:
    return AuthService(UserRepository(db), settings)
