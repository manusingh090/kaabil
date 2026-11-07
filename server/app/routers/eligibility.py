"""Endpoints: POST /eligibility/check, GET /schemes"""
from fastapi import APIRouter
from sqlalchemy import select

from app.core.deps import DbDep, UserDep
from app.core.roles import Role
from app.models import Profile, Scheme
from app.schemas.core import EligibilityIn, EligibilityOut
from app.services import eligibility

router = APIRouter(tags=["eligibility"])


@router.post("/eligibility/check", response_model=EligibilityOut)
def check(body: EligibilityIn, user: UserDep, db: DbDep) -> EligibilityOut:
    """Students: request facts are merged over their stored profile facts. Others: request facts only."""
    facts = {}
    if user.role == Role.STUDENT:
        profile = db.get(Profile, user.id)
        facts = dict(profile.facts or {}) if profile else {}
    facts.update({k: v for k, v in body.facts.items() if v is not None})
    return EligibilityOut(results=eligibility.check_all(db, facts, body.scheme_ids), facts_used=facts)


@router.get("/schemes")
def list_schemes(user: UserDep, db: DbDep) -> list[dict]:
    return [
        {"id": s.id, "name": s.name, "benefit_inr": s.benefit_inr, "deadline": s.deadline, "documents": s.documents,
         "apply_url": s.apply_url, "source_url": s.source_url, "last_checked": s.last_checked, "version": s.version}
        for s in db.scalars(select(Scheme).order_by(Scheme.name))
    ]
