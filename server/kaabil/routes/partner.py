from datetime import datetime

from fastapi import APIRouter

from kaabil.routes.common import AUTH, ERRORS, not_built, roles
from kaabil.schemas.api.connect import OpportunityOut
from kaabil.schemas.api.missions import MissionOut
from kaabil.schemas.api.partner import PartnerReportOut

router = APIRouter(tags=["partner"], responses=ERRORS, dependencies=AUTH)
PARTNER = roles("partner", "admin")


@router.get("/partner/missions", response_model=list[MissionOut], openapi_extra=PARTNER)
def my_missions() -> list[MissionOut]:
    not_built()


@router.get("/partner/opportunities", response_model=list[OpportunityOut], openapi_extra=PARTNER)
def my_opportunities() -> list[OpportunityOut]:
    not_built()


@router.get("/partner/report", response_model=PartnerReportOut, openapi_extra=PARTNER)
def report(period_from: datetime, period_to: datetime) -> PartnerReportOut:
    """For CSR funders and districts: every rupee traced to a verified mission. Counts only."""
    not_built()
