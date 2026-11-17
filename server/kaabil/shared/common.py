"""Types shared by every layer: the API, LangGraph state, agent outputs and MongoDB documents.

Conventions:
- Money is whole rupees (int). Ranges carry their period and their source.
- Ids: user-made records use a MongoDB ObjectId as a 24-character hex string; catalog records
  (careers, schemes, skills) use short slugs such as `central_sector_scholarship`.
- Times are timezone-aware UTC datetimes.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, HttpUrl, model_validator

# ---------------------------------------------------------------- basic values

Lang = Literal["hi", "mr", "en"]
"""Languages the student can pick: Hindi, Marathi, English."""

Role = Literal["student", "teacher", "partner", "mentor", "admin"]
"""Login roles. The first four are app views; `admin` approves data changes (Data Updater)."""

PartnerType = Literal["panchayat", "shg", "csr", "employer", "district"]

Workflow = Literal["profile", "career", "eligibility"]
"""The three student workflows the Guide routes to (buttons: Know me, Plan my path, Find money)."""

ObjectIdStr = Annotated[str, Field(pattern=r"^[0-9a-f]{24}$", examples=["665f1c2ab3e4d5f6a7b8c9d0"])]
Slug = Annotated[
    str, Field(pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$", max_length=64, examples=["central_sector_scholarship"])
]
ClientId = Annotated[
    str,
    Field(
        min_length=8,
        max_length=64,
        pattern=r"^[A-Za-z0-9-]+$",
        description="Id made on the phone (a UUID), so retries are idempotent",
    ),
]
Rupees = Annotated[int, Field(ge=0, description="Whole rupees")]
Probability = Annotated[float, Field(ge=0.0, le=1.0)]
PhoneE164 = Annotated[str, Field(pattern=r"^\+91[6-9]\d{9}$", examples=["+919800000001"])]


def utcnow() -> datetime:
    return datetime.now(UTC)


class Model(BaseModel):
    """Base for every schema: unknown fields are rejected, so typos fail loudly."""

    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- sources and citations


def _official_link(url: HttpUrl) -> HttpUrl:
    host = (url.host or "").lower()
    if url.scheme != "https" or not (host.endswith(".gov.in") or host.endswith(".nic.in")):
        raise ValueError("only official https .gov.in or .nic.in links are allowed")
    return url


OfficialUrl = Annotated[HttpUrl, AfterValidator(_official_link)]
"""Eligibility guardrail: only official government links (the National Scholarship Portal is
scholarships.gov.in)."""


class Source(Model):
    """Where a number or fact came from, and when it was last checked."""

    name: str = Field(examples=["PLFS 2023-24"])
    url: HttpUrl | None = None
    checked_on: date


class Clause(Model):
    """A cited part of a scheme's official text."""

    scheme_id: Slug
    clause_id: str = Field(max_length=32, examples=["3.1"])
    text: str = Field(
        max_length=2000,
        examples=["Students pursuing regular courses (not correspondence or distance mode) are eligible."],
    )
    source_url: OfficialUrl


# ---------------------------------------------------------------- ranges


class RupeeRange(Model):
    """Cost or income is always shown as a range with its source, never a promise."""

    min: Rupees
    max: Rupees
    period: Literal["one_time", "month", "year"]
    source: Source

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.min > self.max:
            raise ValueError("min must not exceed max")
        return self


class MonthsRange(Model):
    min: Annotated[int, Field(ge=0)]
    max: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.min > self.max:
            raise ValueError("min must not exceed max")
        return self


class Amount(Model):
    """A fixed amount from the database (scheme money, mission pay). Never written by an LLM."""

    label: str = Field(examples=["Years 1 to 3 of a degree"])
    rupees: Rupees
    period: Literal["one_time", "month", "year"]


# ---------------------------------------------------------------- places


class GeoPoint(Model):
    """GeoJSON point, so MongoDB 2dsphere indexes work. Order is [longitude, latitude]."""

    type: Literal["Point"] = "Point"
    coordinates: tuple[Annotated[float, Field(ge=-180, le=180)], Annotated[float, Field(ge=-90, le=90)]]


class Place(Model):
    village: str | None = None
    district: str | None = None
    state: str | None = None


# ---------------------------------------------------------------- eligibility values

Verdict = Literal["met", "not_met", "not_sure"]
"""One criterion, judged by the AI or checked by a rule."""

EligibilityStatus = Literal["eligible", "not_eligible", "not_sure"]
"""The only three answers a student ever sees. Never 'you will get it'."""


# ---------------------------------------------------------------- errors


class ErrorBody(Model):
    code: str = Field(examples=["not_implemented"])
    message: str


class ErrorOut(Model):
    """Every error response: {"error": {"code": ..., "message": ...}}."""

    error: ErrorBody
