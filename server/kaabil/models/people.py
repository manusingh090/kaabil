"""People: users and teacher classes."""

from __future__ import annotations

from datetime import datetime
from typing import ClassVar

from pydantic import Field

from kaabil.models.base import Index, UserDoc
from kaabil.shared.common import Lang, ObjectIdStr, PartnerType, PhoneE164, Place, Role


class User(UserDoc):
    """Anyone who logs in. The role decides the app view.

    `phone_hash` (keyed hash) is for lookup and `phone_last4` for showing which number is logged in. No API
    response may include the hash. `phone` holds the full number so mentors and their cohort members can
    call each other (demo build, open by design; see server/README.md, "Mentors and cohorts").
    The role is set when the account is made (scripts/seed_users.py); a new phone becomes a student.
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
    phone_last4: str = Field(pattern=r"^\d{4}$")
    phone: PhoneE164 | None = Field(None, description="Full number, saved at login; shown to cohort contacts")
    name: str = Field("", max_length=80)
    lang: Lang = "hi"
    place: Place = Field(default_factory=Place)
    class_id: ObjectIdStr | None = Field(None, description="Students: the class their teacher runs")
    birth_year: int | None = Field(
        None, ge=1950, le=2100, description="Unknown counts as a minor: no payouts, only credits"
    )
    consent_at: datetime | None = Field(None, description="Agreed to use the app and record their voice")
    guardian_consent: bool = False
    sensitive_consent_at: datetime | None = Field(
        None, description="Agreed to be asked income, category and similar (Find money only)"
    )
    disabled: bool = False


class SchoolClass(UserDoc):
    """One teacher's class. Student data stays inside this class (Teacher Helper guardrail)."""

    collection: ClassVar[str] = "classes"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="teacher", keys=(("teacher_id", 1),)),
        Index(name="join_code_unique", keys=(("join_code", 1),), unique=True),
    )

    teacher_id: ObjectIdStr
    name: str = Field(max_length=80, examples=["B.Com 2nd year, 2026-27"])
    institution: str = Field(max_length=120)
    place: Place = Field(default_factory=Place)
    join_code: str = Field(pattern=r"^[A-Z0-9]{6}$", description="Students join the class with this code")
