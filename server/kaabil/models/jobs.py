from datetime import datetime
from typing import ClassVar, Literal

from pydantic import Field

from kaabil.models.base import Index, UserDoc
from kaabil.shared.common import Lang, ObjectIdStr
from kaabil.shared.geo import GeoPoint
from kaabil.shared.jobs import HireStatus, JobDraft, JobStatus
from kaabil.shared.missions import ProofCheck


class EmployerJob(UserDoc):
    collection: ClassVar[str] = "employer_jobs"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="whatsapp_message", keys=(("message_sid", 1),), unique=True),
        Index(name="owner_recent", keys=(("owner_id", 1), ("created_at", -1))),
        Index(name="job_queue", keys=(("status", 1), ("lease_until", 1))),
        Index(name="point", keys=(("point", "2dsphere"),)),
    )
    owner_id: ObjectIdStr
    message_sid: str
    provider: Literal["twilio", "vonage"] = "twilio"
    media_url: str | None = Field(default=None, repr=False)
    media_sid: str | None = None
    lang: Lang
    status: JobStatus = "queued"
    details: JobDraft = Field(default_factory=JobDraft)
    note: str = ""
    transcript: str = ""
    lease_until: datetime | None = None
    claim: str | None = None
    interested: list[ObjectIdStr] = Field(default_factory=list)
    point: GeoPoint | None = Field(
        None, description="Where the work is done, for the map and the Proof Checker's place check"
    )
    radius_m: int = Field(
        300, ge=10, le=5000, description="How far from the point a proof photo still counts"
    )


class JobHire(UserDoc):
    """One student's go at one employer vacancy: interest, the employer's answer, the proof photo with
    the Proof Checker's advice, and the employer's confirmation. Photos are shown only to the student
    and the employer, never traced, and removed when the student deletes their profile."""

    collection: ClassVar[str] = "job_hires"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="job_student_unique", keys=(("job_id", 1), ("student_id", 1)), unique=True),
        Index(name="employer_recent", keys=(("employer_id", 1), ("updated_at", -1))),
        Index(name="student_recent", keys=(("student_id", 1), ("updated_at", -1))),
        Index(name="photo_bands", keys=(("photo_hash_bands", 1),)),
    )

    job_id: ObjectIdStr
    student_id: ObjectIdStr
    employer_id: ObjectIdStr
    status: HireStatus = "interested"
    accepted_at: datetime | None = None
    submitted_at: datetime | None = None
    photo_jpeg: bytes | None = Field(None, repr=False, description="Resized JPEG without its photo record")
    photo_hash: str | None = Field(None, pattern=r"^[0-9a-f]{16}$")
    photo_hash_bands: list[str] = Field(default_factory=list, max_length=8)
    check: ProofCheck | None = None
    attempts: int = Field(0, ge=0)
    employer_note: str | None = Field(None, max_length=300)
    decided_at: datetime | None = None
