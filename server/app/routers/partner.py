"""Endpoints: GET /partner/missions, GET /partner/listings, GET /partner/talent-pool (partner portal dashboards)"""
from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from app.core.deps import DbDep, PartnerDep, require_capability
from app.core.roles import Cap, Role
from app.models import Application, Listing, Mission, MissionAttempt, User
from app.schemas.work import ListingOut, MissionOut, PartnerListingOut, PartnerMissionOut, TalentPoolOut
from app.services import talent

router = APIRouter(prefix="/partner", tags=["partner"])


@router.get("/missions", response_model=list[PartnerMissionOut])
def my_missions(user: PartnerDep, db: DbDep) -> list[PartnerMissionOut]:
    query = select(Mission).order_by(Mission.created_at.desc())
    if user.role != Role.ADMIN:
        query = query.where(Mission.posted_by == user.id)
    out = []
    for m in db.scalars(query):
        counts = dict(db.execute(select(MissionAttempt.teacher_status, func.count()).where(MissionAttempt.mission_id == m.id)
                                 .group_by(MissionAttempt.teacher_status)).all())
        out.append(PartnerMissionOut(**MissionOut.model_validate(m).model_dump(), attempts=sum(counts.values()),
                                     approved=counts.get("approved", 0)))
    return out


@router.get("/talent-pool", response_model=TalentPoolOut)
def talent_pool(db: DbDep, district: str | None = None,
                user: User = Depends(require_capability(Cap.TALENT_POOL))) -> TalentPoolOut:
    """Verified skills among students in a district (default: the caller's district). Counts only, never identities."""
    return talent.talent_pool(db, district or user.district)


@router.get("/listings", response_model=list[PartnerListingOut])
def my_listings(user: PartnerDep, db: DbDep) -> list[PartnerListingOut]:
    query = select(Listing).order_by(Listing.created_at.desc())
    if user.role != Role.ADMIN:
        query = query.where(Listing.partner_id == user.id)
    out = []
    for l in db.scalars(query):
        count = db.scalar(select(func.count()).select_from(Application).where(
            Application.target_type == "listing", Application.target_id == str(l.id))) or 0
        out.append(PartnerListingOut(**ListingOut.model_validate(l).model_dump(), applications=count))
    return out
