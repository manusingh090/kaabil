"""Gaon Missions lifecycle and Proof of Skill credentials."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import Settings
from app.core.errors import AppError, conflict, forbidden, not_found
from app.models import Credential, Mission, MissionAttempt, Skill, User, WalletEntry
from app.providers import Providers
from app.schemas.work import CredentialOut
from app.services import audit, wallet
from app.services.classes import can_act_for_student
from app.services.vc import build_vc


def _check_owned_keys(keys: list[str], user_id: uuid.UUID) -> None:
    for key in keys:
        if not key or key.split("/")[1:2] != [str(user_id)]:
            raise AppError(400, "invalid_key", f"Upload key {key!r} does not belong to this student")


def basic_check(mission: Mission, photo_keys: list[str], audio_key: str | None, transcript: str) -> dict:
    """Rule-based evidence check. The AI photo check (P1) can replace this behind the same field."""
    photos_needed = min(max(len(mission.steps or []), 1), 3)
    checks = {"has_photo": bool(photo_keys), "has_voice_or_text": bool(audio_key or transcript.strip()),
              "enough_photos": len(photo_keys) >= photos_needed}
    return {"method": "rules", "status": "pass" if all(checks.values()) else "needs_review", "checks": checks}


def create_attempt(db: Session, mission_id: uuid.UUID, user: User, *, attempt_id: uuid.UUID | None,
                   photo_keys: list[str], audio_key: str | None, transcript: str) -> MissionAttempt:
    """Shared by POST /missions/{id}/attempts and the mission_attempt.created sync event. Idempotent on attempt_id."""
    if attempt_id is not None:
        existing = db.get(MissionAttempt, attempt_id)
        if existing is not None:
            if existing.user_id != user.id:
                raise conflict("attempt_id_taken", "Attempt id already used")
            return existing
    mission = db.get(Mission, mission_id)
    if mission is None:
        raise not_found("Mission")
    if mission.status != "open":
        raise conflict("mission_closed", "This mission is closed")
    _check_owned_keys(photo_keys + ([audio_key] if audio_key else []), user.id)
    attempt = MissionAttempt(
        id=attempt_id or uuid.uuid4(), mission_id=mission.id, user_id=user.id, photo_keys=photo_keys,
        audio_key=audio_key, transcript=transcript, ai_check=basic_check(mission, photo_keys, audio_key, transcript),
    )
    db.add(attempt)
    db.flush()
    return attempt


def issue_credential(db: Session, providers: Providers, *, student: User, skill_id: str, evidence: dict,
                     issued_by: User, attempt_id: uuid.UUID | None = None) -> Credential:
    skill = db.get(Skill, skill_id)
    if skill is None:
        raise not_found("Skill")
    cred_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    vc = build_vc(credential_id=str(cred_id), issuer=providers.signer.issuer, subject_id=str(student.id),
                  subject_name=student.name, skill_id=skill.id, skill_name=skill.name_en, evidence=evidence, issued_at=now)
    credential = Credential(id=cred_id, user_id=student.id, attempt_id=attempt_id, vc=vc,
                            signature=providers.signer.sign(vc), issued_at=now)
    db.add(credential)
    audit.record(db, issued_by.id, "credential.issue", str(cred_id), student_id=str(student.id), skill_id=skill.id)
    db.flush()
    return credential


def credential_out(credential: Credential, settings: Settings) -> CredentialOut:
    return CredentialOut(id=credential.id, user_id=credential.user_id, vc=credential.vc, signature=credential.signature,
                         issued_at=credential.issued_at,
                         verify_url=f"{settings.public_base_url}/credentials/verify/{credential.id}")


def review_attempt(db: Session, providers: Providers, reviewer: User, attempt_id: uuid.UUID, approve: bool,
                   note: str) -> tuple[MissionAttempt, Credential | None, WalletEntry | None]:
    attempt = db.get(MissionAttempt, attempt_id)
    if attempt is None:
        raise not_found("Attempt")
    if not can_act_for_student(db, reviewer, attempt.user_id) or reviewer.id == attempt.user_id:
        raise forbidden("Only the student's teacher can review this attempt")
    if attempt.teacher_status != "pending":
        raise conflict("already_reviewed", f"Attempt is already {attempt.teacher_status}")
    attempt.teacher_status = "approved" if approve else "rejected"
    attempt.reviewed_by = reviewer.id
    attempt.reviewed_at = datetime.now(timezone.utc)
    attempt.review_note = note
    audit.record(db, reviewer.id, f"attempt.{attempt.teacher_status}", str(attempt.id))
    credential = entry = None
    if approve:
        mission = db.get(Mission, attempt.mission_id)
        student = db.get(User, attempt.user_id)
        if mission.skill_id:
            credential = issue_credential(
                db, providers, student=student, skill_id=mission.skill_id, issued_by=reviewer, attempt_id=attempt.id,
                evidence={"type": "GaonMission", "mission_id": str(mission.id), "mission_title": mission.title,
                          "approved_by": reviewer.name or str(reviewer.id)},
            )
        entry = wallet.pay_for_mission(db, providers, student, mission.pay_inr, f"mission:{mission.id}")
    db.flush()
    return attempt, credential, entry
