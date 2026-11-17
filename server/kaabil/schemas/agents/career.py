"""Career Agent (Plan my path). Careers come only from the catalogue; numbers come from MongoDB."""

from __future__ import annotations

from pydantic import Field

from kaabil.schemas.common import Model, Probability, Slug


class FitScores(Model):
    interest: Probability
    skill: Probability
    reach: Probability = Field(description="Can the student get there: cost, time, distance")
    demand: Probability


class CareerFitOut(Model):
    career_id: Slug = Field(description="Must be an id the agent was given from the catalogue")
    scores: FitScores
    why: str = Field(max_length=300, description="Plain English, from the student's own profile")
    first_steps: list[str] = Field(min_length=1, max_length=5)


class CareerAnswerOut(Model):
    fits: list[CareerFitOut] = Field(description="Every career that fits; no fixed number")
    say: str = Field(max_length=600, description="Short spoken intro. Never promises a job or salary")
