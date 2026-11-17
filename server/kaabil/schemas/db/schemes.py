"""Scholarships and schemes: the official text (as clauses), the hard rules, and every check made.

How eligibility uses these: the Eligibility Agent retrieves clauses by vector search and judges
each criterion; the rules engine checks the scheme's live `SchemeRules` and can veto.
"""

from __future__ import annotations

from datetime import datetime
from typing import ClassVar, Literal

from pydantic import Field

from kaabil.schemas.common import Amount, EligibilityStatus, Lang, Model, ObjectIdStr, OfficialUrl, Slug
from kaabil.schemas.db.base import CatalogDoc, Document, Embedding, Index, UserDoc
from kaabil.schemas.domain import (
    CriterionResult,
    Deadline,
    DocumentNeeded,
    FactKey,
    FactValue,
)


class Scheme(CatalogDoc):
    collection: ClassVar[str] = "schemes"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="active_level", keys=(("active", 1), ("course_levels", 1))),
    )

    name: str = Field(
        max_length=200, examples=["Central Sector Scheme of Scholarship for College and University Students"]
    )
    names_local: dict[Lang, str] = Field(
        default_factory=dict,
        description="Chosen local names. Translation swaps the name for a placeholder and puts this back "
        "(glossary lock), so the student can find it on the portal",
    )
    provider: Literal["central", "state"]
    state: str | None = Field(None, description="For state schemes")
    summary: str = Field(max_length=600)
    course_levels: list[str] = Field(min_length=1, examples=[["ug", "pg"]])
    amounts: list[Amount] = Field(min_length=1)
    deadline: Deadline
    documents: list[DocumentNeeded] = Field(default_factory=list)
    apply_url: OfficialUrl
    notice_url: OfficialUrl = Field(description="The official notice the clauses are taken from")
    live_rule_version: int | None = Field(None, ge=1, description="Which SchemeRules version is live")
    active: bool = True


class SchemeClause(Document):
    """One clause of the official text, embedded for vector search. Cited in every criterion."""

    collection: ClassVar[str] = "scheme_clauses"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(
            name="scheme_clause_version",
            keys=(("scheme_id", 1), ("clause_id", 1), ("version", 1)),
            unique=True,
        ),
    )

    id: ObjectIdStr = Field(alias="_id")
    scheme_id: Slug
    clause_id: str = Field(max_length=32, examples=["3.1"])
    text: str = Field(max_length=2000)
    criterion_ids: list[str] = Field(default_factory=list, description="Criteria this clause speaks to")
    version: int = Field(ge=1, description="Matches the scheme version it was read from")
    embedding: Embedding | None = None


RuleOp = Literal["==", "!=", "<", "<=", ">", ">=", "in", "not_in"]


class HardRule(Model):
    """A hard limit the rules engine checks: `fact op value`.

    A missing or unconfirmed fact gives `not_sure`, never `not_met`.
    """

    criterion_id: str = Field(max_length=40, examples=["regular_course"])
    fact: FactKey
    op: RuleOp
    value: FactValue | list[FactValue]
    clause_id: str = Field(max_length=32)
    message: str = Field(max_length=200, examples=["Only regular courses, not distance or correspondence"])


class SchemeRules(UserDoc):
    """A versioned set of hard rules for one scheme. Old versions are kept so changes can be undone.

    The Data Updater proposes a new version as `draft`; a person approves it to make it `live`.
    """

    collection: ClassVar[str] = "scheme_rules"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="scheme_version_unique", keys=(("scheme_id", 1), ("version", 1)), unique=True),
        Index(
            name="one_live_per_scheme",
            keys=(("scheme_id", 1),),
            unique=True,
            partial_filter={"status": "live"},
        ),
    )

    scheme_id: Slug
    version: int = Field(ge=1)
    status: Literal["draft", "live", "retired"]
    rules: list[HardRule] = Field(min_length=1)
    proposed_by: Literal["data_updater", "person"]
    approved_by: ObjectIdStr | None = None
    approved_at: datetime | None = None


class EligibilityCheck(UserDoc):
    """One scheme checked for one student. Kept so a wrong answer can be traced and fixed."""

    collection: ClassVar[str] = "eligibility_checks"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="student_scheme", keys=(("student_id", 1), ("scheme_id", 1), ("created_at", -1))),
        Index(
            name="teacher_queue",
            keys=(("needs_teacher_check", 1), ("class_id", 1)),
            partial_filter={"needs_teacher_check": True},
        ),
        Index(name="rule_version", keys=(("scheme_id", 1), ("rule_version", 1))),
    )

    student_id: ObjectIdStr
    class_id: ObjectIdStr | None = None
    scheme_id: Slug
    rule_version: int = Field(ge=1)
    status: EligibilityStatus
    needs_teacher_check: bool = False
    criteria: list[CriterionResult]
    missing_documents: list[DocumentNeeded] = Field(default_factory=list)
    answer_log_id: ObjectIdStr | None = None
    teacher_decision: EligibilityStatus | None = None
    teacher_id: ObjectIdStr | None = None
    teacher_note: str | None = Field(None, max_length=300)
    decided_at: datetime | None = None
