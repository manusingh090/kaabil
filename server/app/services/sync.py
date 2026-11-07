"""Outbox sync. Every event has a client UUID; the server records it once, so hub relay + direct sync never duplicate."""
from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.roles import Role
from app.models import Application, Consent, Event, User
from app.providers import Providers
from app.schemas.core import RejectedEvent, SyncBatchIn, SyncOut
from app.services import missions
from app.services.classes import can_act_for_student
from app.services.profiles import get_or_create_profile, merge_facts

Handler = Callable[[Session, Providers, User, dict], None]


def _profile_facts(db: Session, providers: Providers, user: User, payload: dict) -> None:
    facts = payload.get("facts")
    if not isinstance(facts, dict):
        raise ValueError("payload.facts must be an object")
    profile = get_or_create_profile(db, user.id)
    merge_facts(profile, facts)
    profile.version = (profile.version or 0) + 1


def _mission_attempt(db: Session, providers: Providers, user: User, payload: dict) -> None:
    missions.create_attempt(
        db, uuid.UUID(payload["mission_id"]), user, attempt_id=uuid.UUID(payload["attempt_id"]),
        photo_keys=list(payload.get("photo_keys") or []), audio_key=payload.get("audio_key"),
        transcript=payload.get("transcript") or "",
    )


def _application(db: Session, providers: Providers, user: User, payload: dict) -> None:
    target_type, target_id = payload["target_type"], str(payload["target_id"])
    if target_type not in ("listing", "scheme"):
        raise ValueError("target_type must be listing or scheme")
    exists = db.query(Application).filter_by(user_id=user.id, target_type=target_type, target_id=target_id).first()
    if exists is None:
        db.add(Application(user_id=user.id, target_type=target_type, target_id=target_id))


def _consent(db: Session, providers: Providers, user: User, payload: dict) -> None:
    kind = payload["kind"]
    if kind not in ("app_use", "voice", "data_share", "guardian"):
        raise ValueError("unknown consent kind")
    now = datetime.now(timezone.utc)
    db.add(Consent(user_id=user.id, kind=kind, granted_by=payload.get("granted_by", "self"),
                   audio_key=payload.get("audio_key"), granted_at=now))
    if kind == "app_use":
        user.consent_at = user.consent_at or now
    if kind == "guardian":
        user.guardian_consent = True


HANDLERS: dict[str, Handler] = {
    "profile.facts_updated": _profile_facts,
    "mission_attempt.created": _mission_attempt,
    "application.created": _application,
    "consent.granted": _consent,
}


def ingest(db: Session, providers: Providers, caller: User, batch: SyncBatchIn) -> SyncOut:
    accepted: list[uuid.UUID] = []
    duplicates: list[uuid.UUID] = []
    rejected: list[RejectedEvent] = []
    for ev in batch.events:
        if db.get(Event, ev.id) is not None:
            duplicates.append(ev.id)
            continue
        owner_id = ev.user_id or caller.id
        record = Event(id=ev.id, user_id=owner_id, type=ev.type, payload=ev.payload, created_at=ev.created_at,
                       source=batch.source, hub_device_id=batch.hub_device_id)
        owner = db.get(User, owner_id)
        if owner is None or not can_act_for_student(db, caller, owner_id) or (owner_id != caller.id and owner.role != Role.STUDENT):
            rejected.append(RejectedEvent(id=ev.id, error="not allowed to sync for this user"))
            continue  # not recorded: the caller has no right to write this user's history
        handler = HANDLERS.get(ev.type)
        try:
            with db.begin_nested():
                if handler is not None:
                    handler(db, providers, owner, ev.payload)
                    record.status = "applied"
                else:
                    record.status = "stored"
                db.add(record)
            accepted.append(ev.id)
        except (AppError, ValueError, KeyError, TypeError, IntegrityError) as exc:
            message = exc.message if isinstance(exc, AppError) else f"{type(exc).__name__}: {exc}"
            record.status, record.error = "rejected", message[:500]
            db.add(record)  # recorded once, so a retry is a duplicate rather than a repeat
            db.flush()
            rejected.append(RejectedEvent(id=ev.id, error=message[:200]))
    db.flush()
    return SyncOut(accepted=accepted, duplicates=duplicates, rejected=rejected)
