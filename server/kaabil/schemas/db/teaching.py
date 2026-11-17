"""Teacher view: alerts and the teacher's own modules."""

from __future__ import annotations

from datetime import datetime
from typing import ClassVar, Literal

from pydantic import Field

from kaabil.schemas.common import Lang, Model, ObjectIdStr, Rupees
from kaabil.schemas.db.base import Index, UserDoc

AlertKind = Literal[
    "distress", "talent", "eligibility_check", "profile_to_verify", "chat_report", "big_choice"
]


class Alert(UserDoc):
    """Something a teacher should look at. `detail` never holds personal details."""

    collection: ClassVar[str] = "alerts"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="teacher_open", keys=(("teacher_id", 1), ("status", 1), ("created_at", -1))),
    )

    teacher_id: ObjectIdStr
    student_id: ObjectIdStr
    kind: AlertKind
    detail: str = Field(max_length=300)
    ref_id: ObjectIdStr | None = Field(None, description="The check, chat or thread this is about")
    status: Literal["open", "done"] = "open"
    closed_at: datetime | None = None


class Lesson(Model):
    title: str = Field(max_length=120)
    lang: Lang
    body: str = Field(max_length=6000)
    audio_key: str | None = None


class Module(UserDoc):
    """A teaching module a teacher made (Teacher Helper drafts, the teacher decides) and may sell."""

    collection: ClassVar[str] = "modules"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="teacher", keys=(("teacher_id", 1),)),
        Index(name="published", keys=(("status", 1), ("created_at", -1))),
    )

    teacher_id: ObjectIdStr
    title: str = Field(max_length=120)
    summary: str = Field(max_length=600)
    lessons: list[Lesson] = Field(default_factory=list)
    price: Rupees = 0
    status: Literal["draft", "published", "withdrawn"] = "draft"


class Purchase(UserDoc):
    collection: ClassVar[str] = "purchases"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="buyer_module_unique", keys=(("buyer_id", 1), ("module_id", 1)), unique=True),
        Index(name="payment_ref_unique", keys=(("payment_ref", 1),), unique=True),
    )

    buyer_id: ObjectIdStr
    module_id: ObjectIdStr
    price: Rupees
    payment_ref: str = Field(max_length=80)
    status: Literal["pending", "paid", "failed", "refunded"] = "pending"
