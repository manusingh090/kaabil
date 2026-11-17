"""Teacher view: alerts about the teacher's students."""

from __future__ import annotations

from datetime import datetime
from typing import ClassVar, Literal

from pydantic import Field

from kaabil.models.base import Index, UserDoc
from kaabil.shared.common import ObjectIdStr
from kaabil.shared.domain import AlertKind


class Alert(UserDoc):
    """Something a teacher should look at: a distressed student, or a profile to verify.

    `detail` never holds personal details.
    """

    collection: ClassVar[str] = "alerts"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="teacher_open", keys=(("teacher_id", 1), ("status", 1), ("created_at", -1))),
    )

    teacher_id: ObjectIdStr
    student_id: ObjectIdStr
    kind: AlertKind
    detail: str = Field(max_length=300)
    ref_id: ObjectIdStr | None = Field(None, description="The thread or profile this is about")
    status: Literal["open", "done"] = "open"
    closed_at: datetime | None = None
