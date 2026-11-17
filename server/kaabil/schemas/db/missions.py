"""Village Missions: tasks, proof, Proof of Skill credentials and the money ledger."""

from __future__ import annotations

from datetime import datetime
from typing import ClassVar, Literal

from pydantic import Field

from kaabil.schemas.common import GeoPoint, Model, ObjectIdStr, Place, Rupees, Slug, Verdict
from kaabil.schemas.db.base import Index, UserDoc
from kaabil.schemas.domain import PaySplit


class ProofRules(Model):
    min_photos: int = Field(1, ge=1, le=5)
    needs_gps: bool = True
    max_distance_m: int = Field(2000, ge=50, description="Photo GPS must be this close to the mission")
    open_from: datetime
    open_until: datetime


class Mission(UserDoc):
    collection: ClassVar[str] = "missions"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="location", keys=(("location", "2dsphere"),)),
        Index(name="open_district", keys=(("status", 1), ("place.district", 1))),
        Index(name="posted_by", keys=(("posted_by", 1), ("created_at", -1))),
    )

    title: str = Field(max_length=120, examples=["Map the hand pumps in your ward"])
    description: str = Field(max_length=1000)
    skill_id: Slug = Field(description="The skill the Proof of Skill credential names")
    posted_by: ObjectIdStr = Field(description="Partner or teacher")
    funder_id: ObjectIdStr | None = Field(
        None, description="CSR partner paying for it; None = unpaid practice"
    )
    pay: PaySplit | None = Field(default_factory=PaySplit, description="None for unpaid practice missions")
    place: Place
    location: GeoPoint
    proof: ProofRules
    slots: int = Field(ge=1, le=500)
    slots_taken: int = Field(0, ge=0)
    status: Literal["open", "closed"] = "open"


class ProofPhoto(Model):
    key: str = Field(max_length=200, description="Storage key: photo/{student_id}/{uuid}.jpg")
    phash: str = Field(pattern=r"^[0-9a-f]{16}$", description="Perceptual hash (imagehash), to flag reuse")
    taken_at: datetime
    location: GeoPoint | None = None
    faces_blurred: bool = False


class ProofCheck(Model):
    """What the Proof Checker found. It only advises; the teacher signs."""

    shows_task: Verdict
    gps_ok: Verdict
    time_ok: Verdict
    reused_photo_of: ObjectIdStr | None = Field(None, description="Attempt whose photo has the same hash")
    notes: str = Field("", max_length=300)
    model: str = Field(max_length=80, examples=["qwen2.5-vl-7b"])
    checked_at: datetime


class MissionAttempt(UserDoc):
    collection: ClassVar[str] = "mission_attempts"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="student_mission_unique", keys=(("student_id", 1), ("mission_id", 1)), unique=True),
        Index(name="teacher_queue", keys=(("teacher_id", 1), ("teacher_status", 1))),
        Index(name="photo_hashes", keys=(("photos.phash", 1),)),
    )

    client_id: str | None = Field(None, max_length=64, description="Id from the phone, for safe retries")
    mission_id: ObjectIdStr
    student_id: ObjectIdStr
    teacher_id: ObjectIdStr
    photos: list[ProofPhoto] = Field(min_length=1, max_length=5)
    note: str | None = Field(None, max_length=500)
    proof_check: ProofCheck | None = None
    teacher_status: Literal["pending", "approved", "sent_back"] = "pending"
    teacher_note: str | None = Field(None, max_length=300)
    signed_at: datetime | None = None
    credential_id: ObjectIdStr | None = None


class Credential(UserDoc):
    """Proof of Skill. Issued only after the teacher signs. Signed so anyone can verify it."""

    collection: ClassVar[str] = "credentials"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="student", keys=(("student_id", 1),)),
        Index(name="attempt_unique", keys=(("attempt_id", 1),), unique=True),
    )

    student_id: ObjectIdStr
    attempt_id: ObjectIdStr
    skill_id: Slug
    mission_title: str
    signed_by_teacher: ObjectIdStr
    issued_at: datetime
    signature: str = Field(description="Issuer signature over the credential body")
    revoked: bool = False


class LedgerEntry(UserDoc):
    """One money movement. Amounts are whole rupees; never edited, only added."""

    collection: ClassVar[str] = "wallet_ledger"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="user_recent", keys=(("user_id", 1), ("created_at", -1))),
        Index(
            name="source_unique",
            keys=(("source_kind", 1), ("source_id", 1), ("user_id", 1), ("kind", 1)),
            unique=True,
        ),
    )

    user_id: ObjectIdStr
    kind: Literal["earning", "credit", "payout"]
    rupees: Rupees
    source_kind: Literal["mission", "module_sale"]
    source_id: ObjectIdStr
    status: Literal["pending", "paid", "failed"] = "pending"
    payout_ref: str | None = Field(None, max_length=80, description="UPI or bank reference once paid")
