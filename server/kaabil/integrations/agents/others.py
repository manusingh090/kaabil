"""Outputs of the agents called by the app or on a schedule: Proof Checker, Connector,
Teacher Helper and Data Updater. Each only advises; a person decides."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from kaabil.shared.common import Model, ObjectIdStr, Probability, Verdict


class PhotoCheckOut(Model):
    """Proof Checker (Qwen2.5-VL) on one mission photo. GPS, time, reuse and metadata are checked in code."""

    shows_task: Verdict
    what_it_shows: str = Field(max_length=300)
    faces_present: bool
    looks_ai_made: Literal["yes", "no", "not_sure"] = Field(
        "not_sure", description="Visible signs of an AI image tool; advice only, never proof"
    )
    ai_clues: str = Field("", max_length=200)


class MatchOut(Model):
    """Connector: one suggested mentor or opportunity for a student."""

    target_kind: Literal["mentor", "opportunity"]
    target_id: ObjectIdStr
    fit: Probability
    reason: str = Field(max_length=300)


class TalentAlertOut(Model):
    student_id: ObjectIdStr = Field(description="Only students of this teacher's class")
    reason: str = Field(max_length=300)


class ClassSummaryOut(Model):
    """Teacher Helper: suggestions only, the teacher decides."""

    summary: str = Field(max_length=1500)
    talent_alerts: list[TalentAlertOut] = Field(default_factory=list)


class ModuleDraftOut(Model):
    title: str = Field(max_length=120)
    summary: str = Field(max_length=600)
    lesson_titles: list[str] = Field(min_length=1, max_length=12)


class ProposedChangeOut(Model):
    """Data Updater: one change found on an official page. A person approves it before it goes live."""

    target_collection: Literal["schemes", "scheme_clauses", "scheme_rules", "careers", "institutes"]
    target_id: str = Field(max_length=64)
    field: str = Field(max_length=80)
    new_value: Any
    source_quote: str = Field(max_length=2000)
