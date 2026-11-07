"""Admin review queue, deadline reminders and district stats."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.errors import bad_request, conflict, not_found
from app.core.roles import Role
from app.core.security import decrypt_field
from app.models import (Application, Career, ChangeRequest, Course, Exam, Mission, MissionAttempt, Profile, Scheme,
                        Skill, User, WalletEntry)
from app.providers import Providers
from app.schemas.work import ReminderRunOut, StatsOut
from app.services import audit, eligibility, rules
from app.services.catalog import coerce_row
from app.services.messaging import MessagingUnavailable

TABLES = {"schemes": Scheme, "careers": Career, "courses": Course, "exams": Exam, "skills": Skill}


def apply_change(db: Session, request: ChangeRequest) -> None:
    model = TABLES[request.target_table]
    payload = {**request.payload, "id": request.target_id}
    columns = {c.key for c in model.__table__.columns} - {"updated_at", "embedding"}
    unknown = set(payload) - columns
    if unknown:
        raise bad_request("unknown_fields", f"Unknown fields for {request.target_table}: {sorted(unknown)}")
    row = coerce_row(model, payload)
    if model is Scheme:
        try:
            rules.validate_rule(row.get("rule"))
        except rules.RuleError as exc:
            raise bad_request("invalid_rule", str(exc)) from exc
    existing = db.get(model, request.target_id)
    if existing is None:
        db.add(model(**row))
    else:
        for key, value in row.items():
            setattr(existing, key, value)
        if model is Scheme:
            existing.version = (existing.version or 1) + 1
        if model is Career:
            existing.embedding = None  # re-embedded on next Career GPS call


def review(db: Session, admin: User, request_id: uuid.UUID, approve: bool, note: str) -> ChangeRequest:
    request = db.get(ChangeRequest, request_id)
    if request is None:
        raise not_found("Change request")
    if request.status != "pending":
        raise conflict("already_reviewed", f"Change request is already {request.status}")
    if approve:
        apply_change(db, request)
    request.status = "approved" if approve else "rejected"
    request.reviewed_by, request.reviewed_at, request.review_note = admin.id, datetime.now(timezone.utc), note
    audit.record(db, admin.id, f"change_request.{request.status}", str(request.id), table=request.target_table,
                 target_id=request.target_id)
    db.flush()
    return request


def run_reminders(db: Session, providers: Providers, settings: Settings, today: date | None = None,
                  days_ahead: int = 7) -> ReminderRunOut:
    """SMS students about eligible/maybe schemes whose deadline falls within the window and that they have not applied to."""
    today = today or date.today()
    window_end = today + timedelta(days=days_ahead)
    upcoming = list(db.scalars(select(Scheme).where(Scheme.deadline >= today, Scheme.deadline <= window_end)))
    sent = skipped = 0
    if not upcoming:
        return ReminderRunOut(sent=0, skipped=0)
    ids = [s.id for s in upcoming]
    for student, profile in db.execute(select(User, Profile).join(Profile, Profile.user_id == User.id)
                                       .where(User.role == Role.STUDENT)).all():
        applied = set(db.scalars(select(Application.target_id).where(Application.user_id == student.id,
                                                                     Application.target_type == "scheme")))
        due = [r for r in eligibility.check_all(db, profile.facts or {}, ids)
               if r.result in ("eligible", "maybe") and r.scheme_id not in applied]
        phone = decrypt_field(student.phone_enc, settings)
        if not due or not phone:
            skipped += 1
            continue
        first = due[0]
        text = (f"Kaabil: {first.name} ki last date {first.deadline:%d %b}. Documents: {', '.join(first.documents[:3])}."
                + (f" +{len(due) - 1} aur scheme." if len(due) > 1 else ""))
        try:
            providers.sms.send(phone, text)
            sent += 1
            audit.record(db, None, "reminder.sms", str(student.id), scheme_ids=[r.scheme_id for r in due])
        except MessagingUnavailable:
            skipped += 1
    db.flush()
    return ReminderRunOut(sent=sent, skipped=skipped)


def stats(db: Session) -> StatsOut:
    students = db.scalar(select(func.count()).select_from(User).where(User.role == Role.STUDENT)) or 0
    profiles = list(db.scalars(select(Profile).join(User, User.id == Profile.user_id).where(User.role == Role.STUDENT)))
    found = value = 0
    for profile in profiles:
        for r in eligibility.check_all(db, profile.facts or {}):
            if r.result == "eligible":
                found += 1
                value += r.benefit_inr
    wallet_total = db.scalar(select(func.coalesce(func.sum(WalletEntry.amount_inr), 0))
                             .where(WalletEntry.kind.in_(("credit", "earning")))) or 0
    return StatsOut(
        students_onboarded=students,
        profiles_built=sum(1 for p in profiles if p.skills),
        scholarships_found=found,
        scholarship_value_inr=value,
        applications=db.scalar(select(func.count()).select_from(Application)) or 0,
        missions_posted=db.scalar(select(func.count()).select_from(Mission)) or 0,
        missions_approved=db.scalar(select(func.count()).select_from(MissionAttempt)
                                    .where(MissionAttempt.teacher_status == "approved")) or 0,
        money_unlocked_inr=value + int(wallet_total),
    )
