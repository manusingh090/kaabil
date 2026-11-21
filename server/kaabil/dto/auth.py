"""Login: phone OTP, then a token. The role in the token decides the app view."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from kaabil.shared.common import Lang, Model, ObjectIdStr, PartnerType, PhoneE164, Place, Role


class OtpRequest(Model):
    phone: PhoneE164


class OtpSent(Model):
    expires_in_s: int = Field(ge=1)
    resend_after_s: int = Field(ge=0)


class VerifyRequest(Model):
    """Log in. While prototyping the code is fixed (DEV_OTP, "1234" by default).

    A phone with an account logs in with that account's role; a new phone becomes a student.
    """

    phone: PhoneE164
    code: str = Field(pattern=r"^\d{4,6}$", examples=["1234"])
    lang: Lang = Field("hi", description="Used only when the phone is new")


class ClassInfo(Model):
    """The class a student joined, to show on their Home."""

    name: str
    institution: str


class UserOut(Model):
    id: ObjectIdStr
    role: Role
    partner_type: PartnerType | None = None
    name: str
    lang: Lang
    place: Place
    class_id: ObjectIdStr | None = None
    school_class: ClassInfo | None = Field(None, description="Students: the class they joined")
    phone_last4: str = Field(description="Last 4 digits, to show which number is logged in")
    is_minor: bool = Field(description="True when the birth year is unknown")
    consent_at: datetime | None = None
    sensitive_consent_at: datetime | None = None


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
    join_code: str = Field(pattern=r"^[A-Z0-9]{6}$", description="Upper case, as the teacher's app shows it")
