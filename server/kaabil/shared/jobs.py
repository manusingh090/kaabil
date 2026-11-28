"""Employer vacancies. A draft can have gaps; the employer supplies every field before publication."""

from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from kaabil.shared.common import Model

MAX_MEDIA_BYTES = 8 * 1024 * 1024

JobText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Openings = Annotated[int, Field(ge=1, le=1000)]
Pay = Annotated[int, Field(gt=0, le=10_000_000)]
Period = Literal["hour", "day", "week", "month", "task"]
JobStatus = Literal["queued", "processing", "draft", "published", "closed"]


class JobDraft(Model):
    shop: JobText | None = None
    role: JobText | None = None
    village: JobText | None = None
    days: JobText | None = None
    hours: JobText | None = None
    openings: Openings | None = None
    pay: Pay | None = None
    period: Period | None = None


class ConfirmedJob(JobDraft):
    shop: JobText
    role: JobText
    village: JobText
    days: JobText
    hours: JobText
    openings: Openings
    pay: Pay
    period: Period


HireStatus = Literal["interested", "accepted", "declined", "proof_sent", "redo", "confirmed"]
"""One student and one vacancy. interested: the student tapped "I'm interested" and the employer has
their details. accepted or declined: the employer's answer; numbers are shared only after accepted.
proof_sent: a photo of the work waits for the employer. redo: the employer asked for a new photo, with
a note. confirmed: the employer said the work is done; a Proof of Skill goes on the Kaabil Card."""

HireDecision = Literal["accept", "decline"]
ProofDecision = Literal["confirm", "redo"]
