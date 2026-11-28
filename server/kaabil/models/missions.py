"""Village Missions: the catalogue, each student's mission with its photo proof, and the money ledger."""

from __future__ import annotations

from datetime import datetime
from typing import ClassVar

from pydantic import Field

from kaabil.models.base import Document, Index, UserDoc
from kaabil.shared.common import ObjectIdStr, Rupees, Slug, utcnow
from kaabil.shared.missions import MissionEntry, Payee, PayStatus, ProofCheck, TaskStatus


class Mission(Document):
    """One mission. `_id` is the slug. Written only by `scripts/seed_missions.py`."""

    collection: ClassVar[str] = "missions"

    id: Slug = Field(alias="_id")
    entry: MissionEntry
    catalogue_version: int = Field(ge=1)
    active: bool = True
    added_at: datetime | None = Field(
        None, description="When the seed first added it (new-mission alerts); None for older missions"
    )
    updated_at: datetime = Field(default_factory=utcnow)


class MissionTask(UserDoc):
    """One student's go at one mission. A student does each mission once.

    The photo is stored resized, with its hidden photo record (EXIF) removed after GPS and time are read,
    and is shown only to the student and their teacher.
    """

    collection: ClassVar[str] = "mission_tasks"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="student_mission_unique", keys=(("student_id", 1), ("mission_id", 1)), unique=True),
        Index(name="teacher_status", keys=(("teacher_id", 1), ("status", 1), ("submitted_at", 1))),
        Index(
            name="photo_hash", keys=(("photo_hash", 1),), partial_filter={"photo_hash": {"$type": "string"}}
        ),
        Index(name="photo_bands", keys=(("photo_hash_bands", 1),)),
    )

    student_id: ObjectIdStr
    mission_id: Slug
    teacher_id: ObjectIdStr | None = Field(
        None, description="The teacher who signs, from the student's class"
    )
    status: TaskStatus = "accepted"
    accepted_at: datetime = Field(default_factory=utcnow)
    submitted_at: datetime | None = None
    photo_jpeg: bytes | None = Field(None, description="Resized JPEG without its photo record")
    photo_hash: str | None = Field(None, pattern=r"^[0-9a-f]{16}$", description="Perceptual hash (dHash)")
    photo_hash_bands: list[str] = Field(
        default_factory=list, max_length=8, description="The hash's 8 bytes, to find near-identical photos"
    )
    check: ProofCheck | None = None
    attempts: int = Field(0, ge=0)
    teacher_note: str | None = Field(None, max_length=300)
    decided_by: ObjectIdStr | None = None
    decided_at: datetime | None = None


class LedgerEntry(UserDoc):
    """One share of one approved mission's money. Written once per task and payee.

    Prototype: nothing is paid out; the entries show where every rupee goes, for CSR funders' audits.
    """

    collection: ClassVar[str] = "ledger"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="task_payee_unique", keys=(("task_id", 1), ("payee", 1)), unique=True),
        Index(name="payee_recent", keys=(("payee_id", 1), ("created_at", -1))),
    )

    task_id: ObjectIdStr
    mission_id: Slug
    student_id: ObjectIdStr
    payee: Payee
    payee_id: ObjectIdStr | None = Field(None, description="None for Kaabil's share")
    rupees: Rupees
    status: PayStatus
    funded_by: str = Field(max_length=120)
