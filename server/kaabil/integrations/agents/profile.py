"""Profile Agent (Know me). The LLM writes; code applies the rules (re-ask once, max 5, next field)."""

from __future__ import annotations

from pydantic import Field

from kaabil.shared.common import Model
from kaabil.shared.domain import ProfileField, ProfileFields


class FieldEvidence(Model):
    field: ProfileField
    quote: str = Field(min_length=1, max_length=1000, description="Exact words from this student's answer")
    is_correction: bool = False


class ProfileTurnOut(Model):
    """After each answer: what was learned, and the next question (or re-ask) to say."""

    extracted: ProfileFields = Field(description="Only what this answer added; strengths and interests only")
    say: str = Field(
        min_length=1,
        max_length=300,
        description="Next question in simple English, building on what the student just said",
    )
    asks_about: ProfileField | None = Field(None, description="Field the question targets; None for a re-ask")
    evidence: list[FieldEvidence] = Field(default_factory=list)


class ReadbackOut(Model):
    summary: str = Field(min_length=1, max_length=600, description="'You help on the farm, repair phones...'")


class CorrectionOut(Model):
    """The student said 'Change': the corrected fields and a new read-back."""

    fields: ProfileFields
    summary: str = Field(min_length=1, max_length=600)
    evidence: list[FieldEvidence] = Field(default_factory=list)
