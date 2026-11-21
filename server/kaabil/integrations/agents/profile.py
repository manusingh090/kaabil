"""Profile Agent (Know me). The LLM writes; code applies the rules (re-ask once, max 5, next field)."""

from __future__ import annotations

from pydantic import Field

from kaabil.shared.common import Model
from kaabil.shared.domain import CourseLevel, ProfileField, ProfileFields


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
    conflict: str | None = Field(
        None,
        max_length=200,
        description="Only if this answer clearly contradicts known_facts (age, class or course, place): "
        "'earlier X, now Y' in a short phrase; else null",
    )
    conflict_quote: str | None = Field(None, max_length=1000, description="Exact words that contradict")
    off_topic_reply: str | None = Field(
        None,
        max_length=200,
        description="Only if the student asked something off-topic: one short helpful sentence; else null",
    )


class IntroOut(Model):
    """The answer to the name and age question. Loose on purpose: code checks and drops bad values."""

    name: str | None = Field(None, max_length=200, description="The student's name as said, in Latin letters")
    age: int | None = Field(None, description="Age in years")
    quote: str | None = Field(
        None, max_length=1000, description="Exact words from student_message giving these"
    )


class StudiesOut(Model):
    """The answer to the studies question. Loose on purpose: code checks ranges and drops bad values."""

    course_level: CourseLevel | None = Field(
        None, description="school, iti, diploma, ug (graduation) or pg (post-graduation)"
    )
    class_level: int | None = Field(None, description="School class number, only for school students")
    course_name: str | None = Field(
        None, max_length=200, description="'B.Com', 'ITI Electrician'; not school"
    )
    year_of_study: int | None = Field(None, description="Year of the course (1, 2, 3...); not for school")
    district: str | None = Field(None, max_length=200)
    state: str | None = Field(None, max_length=200, description="Indian state")
    quote: str | None = Field(
        None, max_length=1000, description="Exact words from student_message giving these"
    )


class ReadbackOut(Model):
    summary: str = Field(min_length=1, max_length=600, description="'You help on the farm, repair phones...'")


class CorrectionOut(Model):
    """The student said 'Change': the corrected fields and a new read-back."""

    fields: ProfileFields
    summary: str = Field(min_length=1, max_length=600)
    evidence: list[FieldEvidence] = Field(default_factory=list)
    studies: StudiesOut = Field(
        default_factory=StudiesOut, description="Only study details explicitly corrected; others null"
    )
    intro: IntroOut = Field(
        default_factory=IntroOut, description="Only name or age explicitly corrected; others null"
    )
