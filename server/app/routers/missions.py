"""Endpoints: GET/POST /missions, GET /missions/templates, GET /missions/{id}, POST/GET /missions/{id}/attempts,
GET /me/attempts, GET /attempts/pending, POST /attempts/{id}/approve"""
import json
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.core.deps import DbDep, ProvidersDep, SettingsDep, StudentDep, TeacherDep, UserDep, require_capability
from app.core.errors import forbidden, not_found
from app.core.roles import Cap, Role
from app.models import Mission, MissionAttempt, Skill, User
from app.schemas.work import (ApproveIn, ApproveOut, AttemptIn, AttemptOut, MissionIn, MissionOut, MissionTemplate,
                              WalletEntryOut)
from app.services import audit, missions
from app.services.classes import student_ids_for_teacher

router = APIRouter(tags=["missions"])
Poster = require_capability(Cap.POST_MISSIONS)


@router.get("/missions", response_model=list[MissionOut])
def list_missions(user: UserDep, db: DbDep, district: str | None = None, status: str = "open") -> list[MissionOut]:
    query = select(Mission).where(Mission.status == status).order_by(Mission.created_at.desc())
    district = district or (user.district if user.role == Role.STUDENT else None)
    if district:
        query = query.where(Mission.district == district)
    return [MissionOut.model_validate(m) for m in db.scalars(query)]


@router.post("/missions", response_model=MissionOut, status_code=201)
def create_mission(body: MissionIn, db: DbDep, user: User = Depends(Poster)) -> MissionOut:
    if body.skill_id and db.get(Skill, body.skill_id) is None:
        raise not_found("Skill")
    mission = Mission(posted_by=user.id, **body.model_dump())
    db.add(mission)
    audit.record(db, user.id, "mission.create", str(mission.id), pay_inr=body.pay_inr)
    db.commit()
    return MissionOut.model_validate(mission)


@router.get("/missions/templates", response_model=list[MissionTemplate])
def mission_templates(settings: SettingsDep, db: DbDep,
                      user: User = Depends(require_capability(Cap.MISSION_TEMPLATES))) -> list[MissionTemplate]:
    """Ready-made village tasks (data/missions.json). Skill ids not in the skill dictionary are dropped."""
    path = settings.data_dir / "missions.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = []
    known = set(db.scalars(select(Skill.id)))
    return [MissionTemplate(**{**t, "skill_id": t.get("skill_id") if t.get("skill_id") in known else None}) for t in raw]


@router.get("/missions/{mission_id}", response_model=MissionOut)
def get_mission(mission_id: uuid.UUID, user: UserDep, db: DbDep) -> MissionOut:
    mission = db.get(Mission, mission_id)
    if mission is None:
        raise not_found("Mission")
    return MissionOut.model_validate(mission)


@router.post("/missions/{mission_id}/attempts", response_model=AttemptOut, status_code=201)
def submit_attempt(mission_id: uuid.UUID, body: AttemptIn, user: StudentDep, db: DbDep) -> AttemptOut:
    attempt = missions.create_attempt(db, mission_id, user, attempt_id=body.id, photo_keys=body.photo_keys,
                                      audio_key=body.audio_key, transcript=body.transcript)
    db.commit()
    return AttemptOut.model_validate(attempt)


@router.get("/missions/{mission_id}/attempts", response_model=list[AttemptOut])
def mission_attempts(mission_id: uuid.UUID, user: UserDep, db: DbDep) -> list[AttemptOut]:
    mission = db.get(Mission, mission_id)
    if mission is None:
        raise not_found("Mission")
    query = select(MissionAttempt).where(MissionAttempt.mission_id == mission.id).order_by(MissionAttempt.created_at)
    if user.role == Role.TEACHER:
        query = query.where(MissionAttempt.user_id.in_(student_ids_for_teacher(db, user.id)))
    elif user.role != Role.ADMIN and mission.posted_by != user.id:
        raise forbidden("Only the poster, teachers and admins can see attempts")
    return [AttemptOut.model_validate(a) for a in db.scalars(query)]


@router.get("/me/attempts", response_model=list[AttemptOut])
def my_attempts(user: StudentDep, db: DbDep) -> list[AttemptOut]:
    rows = db.scalars(select(MissionAttempt).where(MissionAttempt.user_id == user.id).order_by(MissionAttempt.created_at.desc()))
    return [AttemptOut.model_validate(a) for a in rows]


@router.get("/attempts/pending", response_model=list[AttemptOut])
def pending_attempts(user: TeacherDep, db: DbDep) -> list[AttemptOut]:
    query = select(MissionAttempt).where(MissionAttempt.teacher_status == "pending").order_by(MissionAttempt.created_at)
    if user.role == Role.TEACHER:
        query = query.where(MissionAttempt.user_id.in_(student_ids_for_teacher(db, user.id)))
    return [AttemptOut.model_validate(a) for a in db.scalars(query)]


@router.post("/attempts/{attempt_id}/approve", response_model=ApproveOut)
def review(attempt_id: uuid.UUID, body: ApproveIn, user: TeacherDep, db: DbDep, providers: ProvidersDep,
           settings: SettingsDep) -> ApproveOut:
    attempt, credential, entry = missions.review_attempt(db, providers, user, attempt_id, body.approve, body.note)
    db.commit()
    return ApproveOut(
        attempt=AttemptOut.model_validate(attempt),
        credential=missions.credential_out(credential, settings) if credential else None,
        wallet_entry=WalletEntryOut.model_validate(entry) if entry else None,
    )
