"""Endpoints: POST /consent, GET /consent, POST /consent/{id}/revoke"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter
from sqlalchemy import select

from app.core.deps import DbDep, UserDep
from app.core.errors import not_found
from app.models import Consent
from app.schemas.core import ConsentIn, ConsentOut
from app.services import audit

router = APIRouter(prefix="/consent", tags=["consent"])


@router.post("", response_model=ConsentOut, status_code=201)
def grant(body: ConsentIn, user: UserDep, db: DbDep) -> ConsentOut:
    now = datetime.now(timezone.utc)
    consent = Consent(user_id=user.id, kind=body.kind, granted_by=body.granted_by, audio_key=body.audio_key, granted_at=now)
    db.add(consent)
    if body.kind == "app_use":
        user.consent_at = user.consent_at or now
    if body.kind == "guardian":
        user.guardian_consent = True
    audit.record(db, user.id, "consent.grant", body.kind, granted_by=body.granted_by)
    db.commit()
    return ConsentOut.model_validate(consent)


@router.get("", response_model=list[ConsentOut])
def list_mine(user: UserDep, db: DbDep) -> list[ConsentOut]:
    rows = db.scalars(select(Consent).where(Consent.user_id == user.id).order_by(Consent.granted_at.desc()))
    return [ConsentOut.model_validate(c) for c in rows]


@router.post("/{consent_id}/revoke", response_model=ConsentOut)
def revoke(consent_id: uuid.UUID, user: UserDep, db: DbDep) -> ConsentOut:
    consent = db.get(Consent, consent_id)
    if consent is None or consent.user_id != user.id:
        raise not_found("Consent")
    consent.revoked_at = consent.revoked_at or datetime.now(timezone.utc)
    if consent.kind == "guardian":
        user.guardian_consent = False
    audit.record(db, user.id, "consent.revoke", consent.kind)
    db.commit()
    return ConsentOut.model_validate(consent)
