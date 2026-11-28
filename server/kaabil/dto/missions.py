"""Village Missions: what the student and their mentor see. Texts come in the `lang` asked for."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import Field

from kaabil.shared.common import Model, ObjectIdStr, Rupees, Slug
from kaabil.shared.missions import MissionPay, ProofCheck, TaskStatus


class MissionOut(Model):
    id: Slug
    title: str
    why: str
    steps: list[str]
    skill: str
    pay: MissionPay = Field(description="The CSR money for this mission and where it goes")
    funded_by: str
    minutes: int
    task_id: ObjectIdStr | None = Field(None, description="The student's task, once accepted")
    status: TaskStatus | None = Field(None, description="None until the student accepts it")
    mentor_note: str | None = Field(None, description="Why the mentor asked for a new photo")
    submitted_at: datetime | None = None


class EarningsOut(Model):
    """The student's share of approved missions. Prototype: recorded, not paid out."""

    approved: int = 0
    owed: Rupees = 0
    held_for_guardian: Rupees = Field(
        0, description="Kept for a guardian: the student is not known to be 18+"
    )


class MissionsOut(Model):
    has_mentor: bool = Field(description="Missions need a mentor to sign them: join a mentor's group first")
    earnings: EarningsOut
    missions: list[MissionOut] = Field(description="The student's own missions first, then open ones")


class ProofSent(Model):
    task_id: ObjectIdStr
    status: TaskStatus
    note: str = Field(description="What happens next, in plain words")


class MissionReviewOut(Model):
    """A photo the mentor has to sign. The checks are advice; the mentor decides."""

    task_id: ObjectIdStr
    student_id: ObjectIdStr
    student_name: str
    cohort_name: str = Field("", description="The mentor's group the student is in")
    mission_id: Slug
    title: str
    photo_shows: str = Field(description="What the photo should show")
    pay: MissionPay
    submitted_at: datetime
    attempts: int
    check: ProofCheck
    flags: list[str] = Field(
        description="Reasons to look closely, most serious first; empty if all looks fine"
    )


class MissionDecisionIn(Model):
    """approve: the student gets the Proof of Skill and the money is recorded. redo: a new photo is needed."""

    decision: Literal["approve", "redo"]
    note: str | None = Field(None, max_length=300, description="Needed when asking for a new photo")


class MissionDecisionOut(Model):
    task_id: ObjectIdStr
    status: TaskStatus
    student_rupees: Rupees = 0
    mentor_rupees: Rupees = 0


class SkillProofOut(Model):
    """A Proof of Skill on the Kaabil Card: a mentor-signed mission, or a job its employer confirmed
    (`mission_id` is then "job_" and the vacancy id, and `confirmed_by` names the employer)."""

    mission_id: Slug
    title: str
    skill: str
    verified_on: date
    confirmed_by: str | None = Field(None, max_length=160, description="The employer, for a confirmed job")
