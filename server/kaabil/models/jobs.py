from datetime import datetime
from typing import ClassVar, Literal

from pydantic import Field

from kaabil.models.base import Index, UserDoc
from kaabil.shared.common import Lang, ObjectIdStr
from kaabil.shared.jobs import JobDraft, JobStatus


class EmployerJob(UserDoc):
    collection: ClassVar[str] = "employer_jobs"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="whatsapp_message", keys=(("message_sid", 1),), unique=True),
        Index(name="owner_recent", keys=(("owner_id", 1), ("created_at", -1))),
        Index(name="job_queue", keys=(("status", 1), ("lease_until", 1))),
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
