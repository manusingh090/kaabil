"""Platform records: the AI answer log and the Data Updater's proposed changes."""

from __future__ import annotations

from datetime import datetime
from typing import Any, ClassVar, Literal

from pydantic import Field, HttpUrl

from kaabil.schemas.common import ObjectIdStr
from kaabil.schemas.db.base import Index, UserDoc

AgentName = Literal[
    "guide",
    "profile",
    "career",
    "eligibility",
    "proof_checker",
    "connector",
    "teacher_helper",
    "data_updater",
]


class AnswerLog(UserDoc):
    """Every AI answer, with the model, prompt and data version behind it.

    If an answer turns out wrong, this finds every student who got it, so they and their teacher
    can be told, the change rolled back, fixed and re-tested. No personal details are stored here.
    """

    collection: ClassVar[str] = "answer_log"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="agent_prompt", keys=(("agent", 1), ("prompt_version", 1), ("created_at", -1))),
        Index(name="data_version", keys=(("data_version", 1),)),
        Index(name="student", keys=(("student_id", 1), ("created_at", -1))),
    )

    agent: AgentName
    student_id: ObjectIdStr | None = None
    thread_id: ObjectIdStr | None = None
    model: str = Field(max_length=80, examples=["sarvam-105b"])
    used_backup_model: bool = False
    prompt_version: str = Field(max_length=40, examples=["eligibility@3"])
    data_version: str = Field(max_length=120, examples=["central_sector_scholarship:rules@2"])
    input_hash: str = Field(pattern=r"^[0-9a-f]{64}$", description="sha256 of the masked input")
    output: dict[str, Any] = Field(description="The validated structured output")
    guard_flags: list[str] = Field(default_factory=list, description="e.g. prompt_injection, pii_masked")
    latency_ms: int = Field(ge=0)


class DataChange(UserDoc):
    """A change the Data Updater proposes after its weekly read. A person approves it first."""

    collection: ClassVar[str] = "data_changes"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="status_recent", keys=(("status", 1), ("created_at", -1))),
        Index(name="target", keys=(("target_collection", 1), ("target_id", 1))),
    )

    target_collection: Literal["schemes", "scheme_clauses", "scheme_rules", "careers", "institutes"]
    target_id: str = Field(max_length=64)
    before: dict[str, Any] | None = Field(None, description="None when adding a new record")
    after: dict[str, Any]
    source_url: HttpUrl
    source_quote: str = Field(max_length=2000, description="The text on the page that supports the change")
    fetched_at: datetime
    proposed_by: Literal["data_updater", "person"]
    status: Literal["proposed", "approved", "rejected", "rolled_back"] = "proposed"
    reviewed_by: ObjectIdStr | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = Field(None, max_length=300)
