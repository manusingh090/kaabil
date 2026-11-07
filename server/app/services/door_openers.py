"""Door Openers: mentor invites, teacher-visible threads, and the WhatsApp bridge."""
from __future__ import annotations

import logging
import secrets
import string
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.errors import conflict, forbidden, not_found
from app.core.roles import Role
from app.core.security import decrypt_field, normalize_phone
from app.models import Mentor, Message, Thread, User
from app.providers import Providers
from app.services import audit
from app.services.classes import can_act_for_student
from app.services.messaging import MessagingUnavailable
from app.services.users import create_user, find_by_phone

log = logging.getLogger("kaabil.door_openers")
WINDOW = timedelta(hours=24)
_CODE_ALPHABET = string.ascii_uppercase + string.digits


def _join_code(db: Session) -> str:
    while True:
        code = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(6))
        if db.scalar(select(Mentor).where(Mentor.join_code == code)) is None:
            return code


def invite_mentor(db: Session, settings: Settings, teacher: User, *, phone: str, name: str, workplace: str, city: str,
                  student_id: uuid.UUID) -> tuple[Mentor, Thread]:
    student = db.get(User, student_id)
    if student is None or student.role != Role.STUDENT:
        raise not_found("Student")
    if not can_act_for_student(db, teacher, student_id):
        raise forbidden("You can invite mentors only for your own students")
    user = find_by_phone(db, phone, settings)
    if user is None:
        user = create_user(db, settings, phone=phone, role=Role.MENTOR, name=name, district=student.district)
    elif user.role != Role.MENTOR:
        raise conflict("phone_in_use", "This phone belongs to a non-mentor account")
    mentor = db.get(Mentor, user.id)
    if mentor is None:
        mentor = Mentor(user_id=user.id, workplace=workplace, city=city, invited_by=teacher.id, join_code=_join_code(db))
        db.add(mentor)
    thread = db.scalar(select(Thread).where(Thread.student_id == student.id, Thread.mentor_id == user.id))
    if thread is None:
        thread = Thread(student_id=student.id, mentor_id=user.id, teacher_id=teacher.id)
        db.add(thread)
    audit.record(db, teacher.id, "mentor.invite", str(user.id), student_id=str(student.id))
    db.flush()
    return mentor, thread


def mark_verified(db: Session, mentor_user: User) -> Mentor:
    mentor = db.get(Mentor, mentor_user.id)
    if mentor is None:
        raise not_found("Mentor invite")
    if mentor.verified_at is None:
        mentor.verified_at = datetime.now(timezone.utc)
        mentor.verified_by = "otp"
        audit.record(db, mentor_user.id, "mentor.verified", str(mentor_user.id))
    return mentor


def threads_for(db: Session, user: User) -> list[Thread]:
    query = select(Thread).order_by(Thread.created_at.desc())
    if user.role != Role.ADMIN:
        query = query.where(or_(Thread.student_id == user.id, Thread.mentor_id == user.id, Thread.teacher_id == user.id))
    return list(db.scalars(query))


def get_thread_for(db: Session, user: User, thread_id: uuid.UUID) -> Thread:
    thread = db.get(Thread, thread_id)
    if thread is None:
        raise not_found("Thread")
    if user.role != Role.ADMIN and user.id not in (thread.student_id, thread.mentor_id, thread.teacher_id):
        raise forbidden("You are not part of this thread")
    return thread


def post_message(db: Session, providers: Providers, settings: Settings, thread: Thread, sender: User, *, text: str,
                 audio_key: str | None, via: str = "app", wa_message_id: str | None = None) -> Message:
    if sender.role == Role.MENTOR:
        mentor = db.get(Mentor, sender.id)
        if mentor is None or mentor.verified_at is None:
            raise forbidden("Verify your phone before messaging")
    message = Message(thread_id=thread.id, sender_id=sender.id, text=text, audio_key=audio_key, via=via,
                      wa_message_id=wa_message_id)
    db.add(message)
    db.flush()
    if via == "app" and sender.id != thread.mentor_id:
        _forward_to_mentor(db, providers, settings, thread, text, audio_key)
    return message


def _forward_to_mentor(db: Session, providers: Providers, settings: Settings, thread: Thread, text: str,
                       audio_key: str | None) -> None:
    """Inside WhatsApp's 24 h window send the text; outside it only the hello_world template is allowed."""
    if not providers.whatsapp.configured:
        return
    mentor = db.get(Mentor, thread.mentor_id)
    mentor_user = db.get(User, thread.mentor_id)
    phone = decrypt_field(mentor_user.phone_enc, settings) if mentor_user else None
    if mentor is None or phone is None or mentor.whatsapp_opt_in_at is None:
        return
    wa_id = phone.lstrip("+")
    last_inbound = mentor.whatsapp_opt_in_at
    if last_inbound.tzinfo is None:
        last_inbound = last_inbound.replace(tzinfo=timezone.utc)
    try:
        if datetime.now(timezone.utc) - last_inbound < WINDOW:
            providers.whatsapp.send_text(wa_id, text or "New voice message from your student in the Kaabil app.")
        else:
            providers.whatsapp.send_template(wa_id)
    except MessagingUnavailable as exc:
        log.warning("WhatsApp forward failed: %s", exc)


def handle_whatsapp(db: Session, providers: Providers, settings: Settings, payload: dict) -> int:
    """Process a Cloud API webhook payload. Returns how many messages were stored. Idempotent on wa_message_id."""
    stored = 0
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            for msg in (change.get("value") or {}).get("messages", []) or []:
                stored += _handle_one(db, providers, settings, msg)
    return stored


def _handle_one(db: Session, providers: Providers, settings: Settings, msg: dict) -> int:
    wa_id, wa_message_id, kind = msg.get("from", ""), msg.get("id"), msg.get("type")
    if not wa_id or not wa_message_id:
        return 0
    if db.scalar(select(Message).where(Message.wa_message_id == wa_message_id)) is not None:
        return 0
    try:
        user = find_by_phone(db, normalize_phone("+" + wa_id), settings)
    except Exception:  # noqa: BLE001 - malformed sender number
        return 0
    if user is None or user.role != Role.MENTOR:
        return 0
    mentor = db.get(Mentor, user.id)
    if mentor is None:
        return 0
    text = ((msg.get("text") or {}).get("body") or "").strip()
    now = datetime.now(timezone.utc)
    if text.upper().startswith("JOIN"):
        if text.split()[-1].upper() == mentor.join_code:
            mentor.whatsapp_opt_in_at = now
            audit.record(db, user.id, "mentor.whatsapp_opt_in", str(user.id))
        return 0
    if mentor.whatsapp_opt_in_at is None:
        return 0  # must send the join code first
    mentor.whatsapp_opt_in_at = now  # every inbound message reopens the 24 h window
    if mentor.verified_at is None:
        return 0
    thread = db.scalar(select(Thread).where(Thread.mentor_id == user.id).order_by(Thread.created_at.desc()))
    if thread is None:
        return 0
    audio_key = None
    if kind == "audio" and (msg.get("audio") or {}).get("id"):
        try:
            data, mime = providers.whatsapp.download_media(msg["audio"]["id"])
            audio_key = f"audio/{user.id}/{uuid.uuid4()}.ogg"
            providers.storage.put(audio_key, data, mime)
        except Exception as exc:  # noqa: BLE001 - keep the message even if media fails
            log.warning("WhatsApp media fetch failed: %s", exc)
            text = text or "[voice note could not be downloaded]"
    elif kind not in ("text", "audio"):
        return 0
    try:
        with db.begin_nested():
            db.add(Message(thread_id=thread.id, sender_id=user.id, text=text, audio_key=audio_key, via="whatsapp",
                           wa_message_id=wa_message_id))
    except IntegrityError:
        return 0
    return 1
