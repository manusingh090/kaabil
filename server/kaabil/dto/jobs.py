from datetime import datetime

from pydantic import Field

from kaabil.shared.common import Model, ObjectIdStr
from kaabil.shared.jobs import ConfirmedJob, HireDecision, HireStatus, JobDraft, JobStatus, ProofDecision
from kaabil.shared.missions import ProofCheck


class EmployerJobOut(Model):
    id: ObjectIdStr
    status: JobStatus
    details: JobDraft
    transcript: str
    note: str
    interested_count: int


class StudentJobOut(Model):
    id: ObjectIdStr
    details: ConfirmedJob
    interested: bool
    hire_id: ObjectIdStr | None = Field(None, description="The student's hire for this vacancy, if any")
    hire_status: HireStatus | None = None
    employer_name: str | None = Field(None, description="Shown once the employer accepts")
    employer_phone: str | None = Field(None, description="Shown once the employer accepts, to call them")
    employer_note: str | None = Field(
        None, description="What the employer asked for when a photo is sent back"
    )


class HireOut(Model):
    """A student who wants one of the employer's vacancies: their details, the employer's answer and,
    once sent, the proof photo's check. The phone number is shown only after the employer accepts."""

    id: ObjectIdStr
    job_id: ObjectIdStr
    role: str
    status: HireStatus
    first_name: str
    studies: str | None = None
    place: str | None = None
    skills: list[str] = Field(default_factory=list, description="From the Kaabil Card")
    card_verified: bool = False
    phone: str | None = Field(None, description="Only after the employer accepts")
    submitted_at: datetime | None = None
    attempts: int = 0
    check: ProofCheck | None = Field(None, description="The Proof Checker's advice on the photo")
    flags: list[str] = Field(default_factory=list, description="Reasons to look closely, most serious first")
    employer_note: str | None = None


class HireDecisionIn(Model):
    decision: HireDecision


class ProofDecisionIn(Model):
    decision: ProofDecision
    note: str | None = Field(None, max_length=300, description="Needed to ask for a new photo")


class ProofSentOut(Model):
    hire_id: ObjectIdStr
    status: HireStatus
