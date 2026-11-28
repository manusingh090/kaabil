"""Village Missions: real village tasks a student does with photo proof, signed by their mentor.

Each mission is CSR-funded at a fixed amount split three ways (student, mentor, Kaabil). Amounts
come from the catalogue in MongoDB, never from an LLM. The Proof Checker only advises; the
mentor always decides.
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
    mentor: Rupees = Field(
        description="For the mentor who signs the proof (the class teacher until 2026-11-28)"
    )
    kaabil: Rupees

    @model_validator(mode="before")
    @classmethod
    def _teacher_share_is_the_mentor_share(cls, data: object) -> object:
        # Catalogues seeded before 2026-11-28 call the signer's share "teacher".
        if isinstance(data, dict) and "teacher" in data and "mentor" not in data:
            data = {("mentor" if k == "teacher" else k): v for k, v in data.items()}
        return data

    @property
    def total(self) -> int:
        return self.student + self.mentor + self.kaabil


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
"""accepted: the student took it on. submitted: a photo waits for the mentor. approved: signed,
paid and on the Kaabil Card. redo: the mentor asked for a new photo (with a note)."""

PayStatus = Literal["owed", "held_for_guardian", "fee"]
"""owed: to be paid out (simulated in the prototype). held_for_guardian: the student is not known to be
18 or over, so their share is kept for a guardian. fee: Kaabil's share, for servers, support, audits."""

Payee = Literal["student", "mentor", "kaabil"]


AiVerdict = Literal["likely", "possible", "no_signs"]
"""likely: the photo's own metadata names an AI tool. possible: the vision model sees AI signs, or the size
matches an image generator and there are no camera details. no_signs: nothing found, which is not proof
of a real photo (metadata can be stripped, and no detector is reliable)."""

REUSE_DISTANCE = 6
"""Two dHashes this close (out of 64 bits) are treated as the same photo."""
HASH_BANDS = 8
"""The 64-bit hash is stored as 8 one-byte bands. Two hashes at most REUSE_DISTANCE (< 8) bits apart
differ in at most REUSE_DISTANCE bands, so they always share a band: looking up photos that share a
band finds every near match without reading every stored hash."""


def hash_bands(photo_hash: str) -> list[str]:
    """The hash's 8 bytes, each tagged with its position ("0a3", "1ff", ...), for the reuse lookup."""
    return [f"{i}{photo_hash[2 * i : 2 * i + 2]}" for i in range(HASH_BANDS)]


PlaceFrom = Literal["photo", "phone"]
"""Where the location came from: the photo's own record (best), or the phone when the proof was sent
(used when the photo has none, as browsers and chat apps often strip it)."""

ReusedFrom = Literal["other_student", "own_other_mission", "own_redo"]
"""Whose earlier photo this one matches: another student's, the same student's for another mission, or
the photo the mentor already asked them to replace."""

Look = Literal["fine", "closely"]


class ProofCheck(Model):
    """What the Proof Checker found. GPS, place, time, reuse and metadata are checked in code; the picture
    by the AI. Advice for whoever confirms the work: it never approves or rejects on its own."""

    shows_task: Verdict = Field(description="The AI's view: does the photo show the task?")
    what_it_shows: str = Field("", max_length=300, description="The AI's short description of the photo")
    faces_present: bool = False
    ai_checked: bool = Field(False, description="False when the AI check was unavailable")
    reused: bool = Field(False, description="The same or a near-identical photo was sent before")
    reused_from: ReusedFrom | None = Field(None, description="Whose earlier photo it matches")
    gps: Literal["present", "missing"] = Field("missing", description="Location in the photo's own record")
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    gps_accuracy_m: float | None = Field(None, ge=0, description="The photo's own location accuracy")
    phone_lat: float | None = Field(None, ge=-90, le=90, description="The phone's location when sending")
    phone_lng: float | None = Field(None, ge=-180, le=180)
    phone_accuracy_m: float | None = Field(None, ge=0)
    phone_gap_m: int | None = Field(
        None, ge=0, description="Distance between the photo's and the phone's location, when both are known"
    )
    place: Verdict = Field("not_sure", description="Taken at the mission's place?")
    place_from: PlaceFrom | None = None
    site_village: str | None = Field(None, max_length=80, description="The nearest place for this mission")
    site_distance_m: int | None = Field(None, ge=0, description="How far from that place it was taken")
    site_radius_m: int | None = Field(None, ge=0, description="The distance that still counts as there")
    site_approximate: bool = Field(False, description="The place is a village centre, not the exact spot")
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
        # These are worked out from the other fields; a stored or echoed copy is ignored.
        if isinstance(data, dict) and data.keys() & COMPUTED:
            data = {k: v for k, v in data.items() if k not in COMPUTED}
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

    def _findings(self) -> list[tuple[str, bool]]:
        """Each reason to look, most serious first, with whether it alone means "look closely"."""
        out: list[tuple[str, bool]] = []
        if self.reused:
            out.append((_REUSED[self.reused_from], True))
        if self.ai_generated == "likely":
            out.append((f"The photo's own record says it was made by {self.ai_tool}", True))
        elif self.ai_generated == "possible":
            why = (
                self.ai_clues or "the AI sees signs of an AI image tool"
                if self.looks_ai_made == "yes"
                else "its size matches AI image tools and it has no camera details"
            )
            out.append((f"It may be AI-made: {why}", True))
        if self.shows_task == "not_met":
            out.append(("The AI thinks the photo does not show the task", True))
        if self.place == "not_met" and self.site_distance_m is not None:
            far = _far(self.site_distance_m)
            if self.place_from == "photo":
                out.append((f"The photo was taken {far} from {self.site_village}", True))
            else:  # the phone's location when sending: the photo may have been sent later from elsewhere
                text = f"The phone was {far} from {self.site_village} when the proof was sent"
                out.append((f"{text}; the photo has no location of its own", False))
        if self.phone_gap_m is not None and self.phone_gap_m > self._gap_allowed():
            text = f"The phone was {_far(self.phone_gap_m)} from where the photo was taken when it was sent"
            out.append((f"{text} (fine if it was sent later from elsewhere)", False))
        if self.time == "not_met":
            out.append(("The photo looks older than the mission", True))
        if self.edited_with:
            out.append((f"Edited with {self.edited_with}", False))
        if self.camera is None and self.ai_generated != "likely":
            out.append((NO_CAMERA, False))
        if self.place == "met" and self.site_approximate:
            spot = f"Taken in {self.site_village}; the exact spot for this mission is not set yet"
            out.append((spot, False))
        if self.faces_present:
            out.append(("People's faces are visible; the photo is shown only to you and the student", False))
        if self.gps == "missing":
            out.append(
                (
                    "No location in the photo; the phone's location is used"
                    if self.place_from == "phone"
                    else "No location in the photo or from the phone",
                    False,
                )
            )
        if not self.ai_checked:
            out.append(("The AI photo check was unavailable; please look carefully", False))
        return out

    def _gap_allowed(self) -> float:
        photo = min(self.gps_accuracy_m or 0.0, 100.0)
        phone = min(self.phone_accuracy_m or 0.0, 2000.0)
        return PHONE_GAP_M + photo + phone

    def flags(self) -> list[str]:
        """Plain reasons to look closely, most serious first."""
        return [text for text, _ in self._findings()]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def look(self) -> Look:
        """fine when nothing serious was found; closely otherwise. Advice only: a person decides."""
        return "closely" if any(serious for _, serious in self._findings()) else "fine"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def summary(self) -> str:
        """One line for the person who confirms the work, worked out in code from the findings."""
        serious = sum(s for _, s in self._findings())
        if serious == 0:
            return "Looks fine"
        return f"Look closely: {serious} thing{'s' if serious > 1 else ''} to check"


NO_CAMERA = "No camera details in the photo: it may be a screenshot, a download or a forwarded photo"
COMPUTED = frozenset({"ai_generated", "look", "summary"})
PHONE_GAP_M = 500
"""The photo's and the phone's locations further apart than this (beyond their accuracy) are noted."""

_REUSED: dict[ReusedFrom | None, str] = {
    "other_student": "Another student sent this photo (or one very like it) before",
    "own_other_mission": "The student sent this photo (or one very like it) for another mission",
    "own_redo": "This is the same photo that was already sent back for a new one",
    None: "This photo (or one very like it) was sent before",
}


def _far(metres: int) -> str:
    return f"{metres} m" if metres < 1000 else f"{metres / 1000:.1f} km"


class SkillProof(Model):
    """One mentor-signed Proof of Skill, shown on the Kaabil Card."""

    mission_id: Slug
    title: LocalText
    skill: LocalText
    verified_on: date
