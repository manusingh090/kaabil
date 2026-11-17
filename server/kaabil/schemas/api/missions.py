"""Village Missions: browse, submit proof, teacher signs, credentials, wallet."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from kaabil.schemas.common import GeoPoint, Model, ObjectIdStr, Place, Rupees, Slug
from kaabil.schemas.db.missions import ProofCheck, ProofRules
from kaabil.schemas.domain import PaySplit


class MissionOut(Model):
    id: ObjectIdStr
    title: str
    description: str
    skill_id: Slug
    place: Place
    location: GeoPoint
    distance_m: int | None = Field(None, description="From the student, when known")
    proof: ProofRules
    pay: PaySplit | None = Field(description="None for unpaid practice missions")
    slots_left: int = Field(ge=0)
    status: Literal["open", "closed"]


class MissionIn(Model):
    title: str = Field(max_length=120)
    description: str = Field(max_length=1000)
    skill_id: Slug
    place: Place
    location: GeoPoint
    proof: ProofRules
    slots: int = Field(ge=1, le=500)
    funder_id: ObjectIdStr | None = None


class PhotoIn(Model):
    """One photo's details; the file itself goes as multipart `photos` in the same order."""

    taken_at: datetime
    location: GeoPoint | None = None


class AttemptForm(Model):
    """Form fields of POST /missions/{id}/attempts, next to the `photos` files."""

    client_id: str = Field(min_length=8, max_length=64)
    photos_meta: list[PhotoIn] = Field(min_length=1, max_length=5)
    note: str | None = Field(None, max_length=500)


class AttemptOut(Model):
    id: ObjectIdStr
    mission_id: ObjectIdStr
    mission_title: str
    student_name: str | None = Field(None, description="Only for the student's own teacher")
    photo_urls: list[str]
    proof_check: ProofCheck | None
    teacher_status: Literal["pending", "approved", "sent_back"]
    teacher_note: str | None
    submitted_at: datetime
    credential_id: ObjectIdStr | None


class SignIn(Model):
    decision: Literal["approve", "send_back"]
    note: str | None = Field(None, max_length=300)


class CredentialOut(Model):
    id: ObjectIdStr
    skill_id: Slug
    skill_name: str
    mission_title: str
    student_first_name: str
    issued_at: datetime
    issuer: str
    signature: str
    revoked: bool


class CredentialCheckOut(Model):
    valid: bool
    credential: CredentialOut | None


class LedgerEntryOut(Model):
    kind: Literal["earning", "credit", "payout"]
    rupees: Rupees
    status: Literal["pending", "paid", "failed"]
    label: str
    at: datetime


class WalletOut(Model):
    balance: Rupees
    pending: Rupees
    entries: list[LedgerEntryOut]
