"""Partner view and admin data review."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field, HttpUrl

from kaabil.schemas.common import Model, ObjectIdStr, Rupees


class PartnerReportOut(Model):
    """For CSR funders and districts: every rupee traced to a verified mission. Counts only."""

    missions_posted: int
    attempts_approved: int
    students_paid: int = Field(ge=0)
    rupees_to_students: Rupees
    rupees_to_teachers: Rupees
    rupees_to_kaabil: Rupees
    period_from: datetime
    period_to: datetime


class DataChangeOut(Model):
    id: ObjectIdStr
    target_collection: str
    target_id: str
    before: dict[str, Any] | None
    after: dict[str, Any]
    source_url: HttpUrl
    source_quote: str
    proposed_by: Literal["data_updater", "person"]
    status: Literal["proposed", "approved", "rejected", "rolled_back"]
    created_at: datetime


class DataChangeDecideIn(Model):
    decision: Literal["approve", "reject"]
    note: str | None = Field(None, max_length=300)
