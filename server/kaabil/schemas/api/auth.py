"""Login: phone OTP, then a token. The role in the token decides the app view."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from kaabil.schemas.common import Lang, Model, ObjectIdStr, PartnerType, PhoneE164, Place, Role


class OtpRequest(Model):
    phone: PhoneE164


class OtpSent(Model):
    expires_in_s: int = Field(ge=1)
    resend_after_s: int = Field(ge=0)


class VerifyRequest(Model):
    phone: PhoneE164
    code: str = Field(pattern=r"^\d{6}$")
    # Used only when the phone is new. Students and teachers may sign themselves up; partners and
    # mentors are created by an admin or a teacher invite.
    role: Literal["student", "teacher"] = "student"
    lang: Lang = "hi"


class UserOut(Model):
    id: ObjectIdStr
    role: Role
    partner_type: PartnerType | None = None
    name: str
    lang: Lang
    place: Place
    class_id: ObjectIdStr | None = None
    is_minor: bool = Field(description="True when the birth year is unknown")
    consent_at: datetime | None = None


class TokenOut(Model):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: UserOut
    is_new: bool


class UserUpdate(Model):
    name: str | None = Field(None, max_length=80)
    lang: Lang | None = None
    place: Place | None = None
    birth_year: int | None = Field(None, ge=1950, le=2100)


class ConsentIn(Model):
    kind: Literal["app_use", "voice", "sensitive_facts"]
    granted_by: Literal["self", "guardian"] = "self"


class JoinClassIn(Model):
    join_code: str = Field(pattern=r"^[A-Z0-9]{6}$")
