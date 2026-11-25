"""Village Missions: real village tasks a student does with photo proof, signed by their teacher.

Each mission is CSR-funded at a fixed amount split three ways (student, teacher, Kaabil). Amounts
come from the catalogue in MongoDB, never from an LLM. The Proof Checker only advises; the
teacher always decides.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import Field, computed_field, model_validator

from kaabil.shared.careers import LocalText
from kaabil.shared.common import Model, Rupees, Slug, Verdict


class MissionPay(Model):
    """Where one mission's CSR money goes. Payouts are recorded in the ledger; nothing is sent yet."""

    student: Rupees
    teacher: Rupees
    kaabil: Rupees

    @property
    def total(self) -> int:
        return self.student + self.teacher + self.kaabil


class MissionEntry(Model):
    """One mission in the catalogue (scripts/data/missions.json)."""

    id: Slug
    title: LocalText
    why: LocalText = Field(description="Who it helps, in one line")
    steps: list[LocalText] = Field(min_length=1, max_length=5)
    skill: LocalText = Field(description="The skill the Proof of Skill names")
    photo_shows: str = Field(
        min_length=10,
        max_length=300,
        description="What the proof photo must show, in plain English, for the Proof Checker",
    )
    pay: MissionPay
    funded_by: str = Field(max_length=120, examples=["CSR partner (demo)"])
    minutes: int = Field(ge=5, le=600, description="About how long it takes")


class MissionCatalogue(Model):
    version: int = Field(ge=1)
    missions: list[MissionEntry] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_ids(self) -> MissionCatalogue:
        ids = [m.id for m in self.missions]
        if len(ids) != len(set(ids)):
            raise ValueError("mission ids must be unique")
        return self


TaskStatus = Literal["accepted", "submitted", "approved", "redo"]
"""accepted: the student took it on. submitted: a photo waits for the teacher. approved: signed,
paid and on the Kaabil Card. redo: the teacher asked for a new photo (with a note)."""

PayStatus = Literal["owed", "held_for_guardian", "fee"]
"""owed: to be paid out (simulated in the prototype). held_for_guardian: the student is not known to be
18 or over, so their share is kept for a guardian. fee: Kaabil's share, for servers, support, audits."""

Payee = Literal["student", "teacher", "kaabil"]


AiVerdict = Literal["likely", "possible", "no_signs"]
"""likely: the photo's own metadata names an AI tool. possible: the vision model sees AI signs, or the size
matches an image generator and there are no camera details. no_signs: nothing found, which is not proof
of a real photo (metadata can be stripped, and no detector is reliable)."""


class ProofCheck(Model):
    """What the Proof Checker found. GPS, time, reuse and metadata are checked in code; the picture by
    the AI. Advice for the teacher only: it never approves or rejects on its own."""

    shows_task: Verdict = Field(description="The AI's view: does the photo show the task?")
    what_it_shows: str = Field("", max_length=300, description="The AI's short description of the photo")
    faces_present: bool = False
    ai_checked: bool = Field(False, description="False when the AI check was unavailable")
    reused: bool = Field(False, description="The same or a near-identical photo was sent before")
    gps: Literal["present", "missing"] = "missing"
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    taken_at: datetime | None = Field(None, description="From the photo's own record, when present")
    time: Verdict = Field("not_sure", description="Taken after the mission was accepted?")
    camera: str | None = Field(None, max_length=80, description="Camera make and model from the metadata")
    software: str | None = Field(None, max_length=80, description="The Software tag, if any")
    edited_with: str | None = Field(None, max_length=80, description="An editing app the metadata names")
    content_credentials: bool = Field(False, description="C2PA Content Credentials are in the file")
    ai_tool: str | None = Field(None, max_length=80, description="An AI tool the metadata names")
    ai_size: bool = Field(False, description="The exact size of an AI image generator")
    looks_ai_made: Literal["yes", "no", "not_sure"] = Field(
        "not_sure", description="The vision model's view: visible signs of an AI image tool?"
    )
    ai_clues: str = Field("", max_length=200)

    @model_validator(mode="before")
    @classmethod
    def _drop_computed(cls, data: object) -> object:
        # ai_generated is worked out from the other fields; a stored or echoed copy is ignored.
        if isinstance(data, dict) and "ai_generated" in data:
            data = {k: v for k, v in data.items() if k != "ai_generated"}
        return data

    @computed_field  # type: ignore[prop-decorator]
    @property
    def ai_generated(self) -> AiVerdict:
        """Made by AI? Strong only when the file itself says so; everything else is a hint."""
        if self.ai_tool:
            return "likely"
        if self.looks_ai_made == "yes" or (self.ai_size and self.camera is None):
            return "possible"
        return "no_signs"

    def flags(self) -> list[str]:
        """Plain reasons for the teacher to look closely, most serious first."""
        out = []
        if self.reused:
            out.append("This photo (or one very like it) was sent before")
        if self.ai_generated == "likely":
            out.append(f"The photo's own record says it was made by {self.ai_tool}")
        elif self.ai_generated == "possible":
            why = (
                self.ai_clues or "the AI sees signs of an AI image tool"
                if self.looks_ai_made == "yes"
                else "its size matches AI image tools and it has no camera details"
            )
            out.append(f"It may be AI-made: {why}")
        if self.shows_task == "not_met":
            out.append("The AI thinks the photo does not show the task")
        if self.time == "not_met":
            out.append("The photo looks older than the mission")
        if self.edited_with:
            out.append(f"Edited with {self.edited_with}")
        if self.camera is None and self.ai_generated != "likely":
            out.append(
                "No camera details in the photo: it may be a screenshot, a download or a forwarded photo"
            )
        if self.faces_present:
            out.append("People's faces are visible; the photo is shown only to you and the student")
        if self.gps == "missing":
            out.append("No location in the photo")
        if not self.ai_checked:
            out.append("The AI photo check was unavailable; please look carefully")
        return out


class SkillProof(Model):
    """One teacher-signed Proof of Skill, shown on the Kaabil Card."""

    mission_id: Slug
    title: LocalText
    skill: LocalText
    verified_on: date
