"""Endpoints: POST /plan, GET /plan/me"""
from fastapi import APIRouter
from sqlalchemy import select

from app.core.deps import DbDep, StudentDep
from app.core.errors import not_found
from app.models import Plan
from app.schemas.core import PlanIn, PlanOut
from app.services import plans

router = APIRouter(prefix="/plan", tags=["plan"])


@router.post("", response_model=PlanOut, status_code=201)
def create_plan(body: PlanIn, user: StudentDep, db: DbDep) -> PlanOut:
    plan = plans.build_plan(db, user.id, body.career_id, body.weekly_hours)
    db.commit()
    return PlanOut.model_validate(plan)


@router.get("/me", response_model=PlanOut)
def latest_plan(user: StudentDep, db: DbDep) -> PlanOut:
    plan = db.scalar(select(Plan).where(Plan.user_id == user.id).order_by(Plan.created_at.desc()).limit(1))
    if plan is None:
        raise not_found("Plan")
    return PlanOut.model_validate(plan)
