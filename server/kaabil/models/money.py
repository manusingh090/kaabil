"""Find money: the scheme catalogue and each student's latest eligibility check."""

from __future__ import annotations

from datetime import datetime
from typing import ClassVar

from pydantic import Field

from kaabil.models.base import Document, Embedding, Index, UserDoc
from kaabil.shared.common import ClientId, Lang, ObjectIdStr, Slug, utcnow
from kaabil.shared.domain import SchemeResult
from kaabil.shared.schemes import SchemeEntry


class Scheme(Document):
    """One scheme with its official clauses. Written only by `scripts/seed_schemes.py`
    (later the Data Updater, after a person approves)."""

    collection: ClassVar[str] = "schemes"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="level_state", keys=(("entry.level", 1), ("entry.state", 1))),
    )

    id: Slug = Field(alias="_id")
    entry: SchemeEntry
    catalogue_version: int = Field(ge=1)
    active: bool = Field(True, description="Vector search filter")
    embedding: Embedding | None = Field(
        None, description="BGE-M3 of name, summary, benefit and criteria (`schemes_embedding` index)"
    )
    embedding_model: str | None = Field(None, max_length=100, description="Model that made `embedding`")
    embedding_hash: str | None = Field(
        None, pattern=r"^[0-9a-f]{64}$", description="text_hash of the embedded text; redo when it changes"
    )
    updated_at: datetime = Field(default_factory=utcnow)


class EligibilityCheck(UserDoc):
    """The student's latest Find money result. One per student; a new check replaces it."""

    collection: ClassVar[str] = "eligibility_checks"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="student_unique", keys=(("student_id", 1),), unique=True),
        Index(name="scheme", keys=(("results.scheme_id", 1),)),
    )

    student_id: ObjectIdStr
    thread_id: ObjectIdStr
    message_id: ClientId
    lang: Lang
    results: list[SchemeResult]
    summary: str = Field(max_length=1500, description="English; spoken to the student after translation")
    facts_used: list[str] = Field(default_factory=list, description="Fact keys the rules checked")
    catalogue_version: int = Field(ge=1)
