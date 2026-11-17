"""People: users, login codes, teacher classes, mentor verification."""

from __future__ import annotations

from datetime import datetime
from typing import ClassVar, Literal

from pydantic import Field

from kaabil.schemas.common import Lang, ObjectIdStr, PartnerType, Place, Role
from kaabil.schemas.db.base import Document, Index, UserDoc


class User(UserDoc):
    """Anyone who logs in. The role decides the app view.

    The phone number is never stored in plain text: `phone_hash` (keyed hash) is for lookup,
    `phone_enc` (encrypted) is for sending SMS. No API response may include either.
    """

    collection: ClassVar[str] = "users"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="phone_hash_unique", keys=(("phone_hash", 1),), unique=True),
        Index(name="role_district", keys=(("role", 1), ("place.district", 1))),
        Index(name="class_members", keys=(("class_id", 1),), partial_filter={"class_id": {"$exists": True}}),
    )

    role: Role
    partner_type: PartnerType | None = Field(None, description="Only for partners")
    phone_hash: str = Field(min_length=32, max_length=128)
    phone_enc: str = Field(min_length=1, max_length=512)
    name: str = Field("", max_length=80)
    lang: Lang = "hi"
    place: Place = Field(default_factory=Place)
    class_id: ObjectIdStr | None = Field(None, description="Students: the class their teacher runs")
    birth_year: int | None = Field(
        None, ge=1950, le=2100, description="Unknown counts as a minor: no payouts, only credits"
    )
    consent_at: datetime | None = None
    guardian_consent: bool = False
    disabled: bool = False


class OtpCode(Document):
    """A login code waiting to be used. MongoDB deletes it when it expires (TTL index)."""

    collection: ClassVar[str] = "otp_codes"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="expires", keys=(("expires_at", 1),), expire_after_seconds=0),
        Index(name="phone_hash", keys=(("phone_hash", 1),)),
    )

    id: ObjectIdStr = Field(alias="_id")
    phone_hash: str = Field(min_length=32, max_length=128)
    code_hash: str = Field(min_length=32, max_length=128, description="Never the code itself")
    attempts: int = Field(0, ge=0)
    expires_at: datetime


class SchoolClass(UserDoc):
    """One teacher's class. Student data stays inside this class (Teacher Helper guardrail)."""

    collection: ClassVar[str] = "classes"
    indexes: ClassVar[tuple[Index, ...]] = (Index(name="teacher", keys=(("teacher_id", 1),)),)

    teacher_id: ObjectIdStr
    name: str = Field(max_length=80, examples=["B.Com 2nd year, 2026-27"])
    institution: str = Field(max_length=120)
    place: Place = Field(default_factory=Place)
    join_code: str = Field(pattern=r"^[A-Z0-9]{6}$", description="Students join the class with this code")


class MentorProfile(UserDoc):
    """A Door Opener. Only verified mentors are matched to students."""

    collection: ClassVar[str] = "mentor_profiles"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="user_unique", keys=(("user_id", 1),), unique=True),
        Index(name="verified_district", keys=(("verified", 1), ("place.district", 1))),
    )

    user_id: ObjectIdStr
    headline: str = Field(max_length=120, examples=["Runs a phone repair shop in Baramati"])
    offers: list[Literal["advice", "apprenticeship", "job"]] = Field(min_length=1)
    career_ids: list[str] = Field(default_factory=list, description="Careers they can speak about")
    place: Place
    verified: bool = False
    verified_by: ObjectIdStr | None = Field(None, description="The teacher or admin who verified them")
    verified_at: datetime | None = None
