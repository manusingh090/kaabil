"""Endpoints: POST /admin/users, POST /admin/schools, POST /admin/change-requests, GET /admin/review-queue,
POST /admin/review/{id}, POST /admin/reminders/run, GET /admin/stats"""
import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select

from app.core.deps import AdminDep, DbDep, ProvidersDep, SettingsDep, require_capability
from app.core.errors import bad_request, conflict
from app.core.roles import Cap, Role
from app.models import ChangeRequest, School, User
from app.schemas.core import UserOut
from app.schemas.work import AdminUserIn, ChangeRequestIn, ChangeRequestOut, ReminderRunOut, ReviewIn, StatsOut
from app.services import admin, audit
from app.services.users import create_user, find_by_phone

router = APIRouter(prefix="/admin", tags=["admin"])
Submitter = require_capability(Cap.SUGGEST_FIX)


class SchoolIn(BaseModel):
    name: str
    district: str
    udise_code: str | None = None


class SchoolOut(SchoolIn):
    id: uuid.UUID


@router.post("/users", response_model=UserOut, status_code=201)
def create_account(body: AdminUserIn, user: AdminDep, db: DbDep, settings: SettingsDep) -> UserOut:
    if body.role == Role.PARTNER and body.partner_type is None:
        raise bad_request("partner_type_required", "Choose the partner type: panchayat, ngo or employer")
    if find_by_phone(db, body.phone, settings) is not None:
        raise conflict("phone_in_use", "An account with this phone already exists")
    account = create_user(db, settings, phone=body.phone, role=body.role, name=body.name, district=body.district,
                          partner_type=body.partner_type if body.role == Role.PARTNER else None)
    audit.record(db, user.id, "admin.create_user", str(account.id), role=body.role, partner_type=account.partner_type)
    db.commit()
    return UserOut.model_validate(account)


@router.post("/schools", response_model=SchoolOut, status_code=201)
def create_school(body: SchoolIn, user: AdminDep, db: DbDep) -> SchoolOut:
    school = School(**body.model_dump())
    db.add(school)
    db.commit()
    return SchoolOut(id=school.id, **body.model_dump())


@router.post("/change-requests", response_model=ChangeRequestOut, status_code=201)
def submit_change(body: ChangeRequestIn, db: DbDep, user: User = Depends(Submitter)) -> ChangeRequestOut:
    request = ChangeRequest(submitted_by=user.id, **body.model_dump())
    db.add(request)
    db.commit()
    return ChangeRequestOut.model_validate(request)


@router.get("/review-queue", response_model=list[ChangeRequestOut])
def review_queue(user: AdminDep, db: DbDep, status: str = "pending") -> list[ChangeRequestOut]:
    rows = db.scalars(select(ChangeRequest).where(ChangeRequest.status == status).order_by(ChangeRequest.created_at))
    return [ChangeRequestOut.model_validate(r) for r in rows]


@router.post("/review/{request_id}", response_model=ChangeRequestOut)
def review(request_id: uuid.UUID, body: ReviewIn, user: AdminDep, db: DbDep) -> ChangeRequestOut:
    request = admin.review(db, user, request_id, body.approve, body.note)
    db.commit()
    return ChangeRequestOut.model_validate(request)


@router.post("/reminders/run", response_model=ReminderRunOut)
def run_reminders(user: AdminDep, db: DbDep, providers: ProvidersDep, settings: SettingsDep, days_ahead: int = 7) -> ReminderRunOut:
    result = admin.run_reminders(db, providers, settings, days_ahead=days_ahead)
    db.commit()
    return result


@router.get("/stats", response_model=StatsOut)
def stats(user: AdminDep, db: DbDep) -> StatsOut:
    return admin.stats(db)
