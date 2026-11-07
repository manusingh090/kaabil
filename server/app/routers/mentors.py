"""Endpoints: POST /mentors/invite, POST /mentors/verify, GET /threads, GET/POST /threads/{id}/messages,
GET/POST /webhooks/whatsapp"""
import json
import uuid

from fastapi import APIRouter, Query, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import select

from app.core.deps import DbDep, ProvidersDep, SettingsDep, TeacherDep, UserDep
from app.core.errors import AppError, bad_request, unavailable
from app.core.roles import Role
from app.core.security import create_access_token, normalize_phone
from app.models import Mentor, Message, User
from app.schemas.core import TokenOut, UserOut
from app.schemas.work import InviteIn, InviteOut, MentorVerifyIn, MessageIn, MessageOut, ThreadOut
from app.services import door_openers
from app.services.otp import OtpError
from app.services.users import find_by_phone

router = APIRouter(tags=["mentors"])


@router.post("/mentors/invite", response_model=InviteOut, status_code=201)
def invite(body: InviteIn, user: TeacherDep, db: DbDep, settings: SettingsDep) -> InviteOut:
    mentor, thread = door_openers.invite_mentor(db, settings, user, phone=body.phone, name=body.name,
                                                workplace=body.workplace, city=body.city, student_id=body.student_id)
    db.commit()
    return InviteOut(mentor_id=mentor.user_id, thread_id=thread.id, join_code=mentor.join_code)


@router.post("/mentors/verify", response_model=TokenOut)
def verify(body: MentorVerifyIn, db: DbDep, settings: SettingsDep, providers: ProvidersDep) -> TokenOut:
    phone = normalize_phone(body.phone)
    try:
        ok = providers.otp.verify(phone, body.code)
    except OtpError as exc:
        raise unavailable(str(exc)) from exc
    if not ok:
        raise AppError(401, "invalid_code", "Wrong or expired code")
    user = find_by_phone(db, phone, settings)
    if user is None or user.role != Role.MENTOR:
        raise AppError(404, "not_found", "No mentor invite for this phone")
    door_openers.mark_verified(db, user)
    db.commit()
    return TokenOut(access_token=create_access_token(user.id, user.role, settings), user=UserOut.model_validate(user),
                    is_new=False)


@router.get("/threads", response_model=list[ThreadOut])
def list_threads(user: UserDep, db: DbDep) -> list[ThreadOut]:
    out = []
    for t in door_openers.threads_for(db, user):
        student, mentor_user, mentor = db.get(User, t.student_id), db.get(User, t.mentor_id), db.get(Mentor, t.mentor_id)
        out.append(ThreadOut(id=t.id, student_id=t.student_id, student_name=student.name if student else "",
                             mentor_id=t.mentor_id, mentor_name=mentor_user.name if mentor_user else "",
                             mentor_workplace=mentor.workplace if mentor else "",
                             mentor_verified=bool(mentor and mentor.verified_at), teacher_id=t.teacher_id,
                             created_at=t.created_at))
    return out


@router.get("/threads/{thread_id}/messages", response_model=list[MessageOut])
def list_messages(thread_id: uuid.UUID, user: UserDep, db: DbDep) -> list[MessageOut]:
    thread = door_openers.get_thread_for(db, user, thread_id)
    rows = db.scalars(select(Message).where(Message.thread_id == thread.id).order_by(Message.created_at))
    return [MessageOut.model_validate(m) for m in rows]


@router.post("/threads/{thread_id}/messages", response_model=MessageOut, status_code=201)
def post_message(thread_id: uuid.UUID, body: MessageIn, user: UserDep, db: DbDep, providers: ProvidersDep,
                 settings: SettingsDep) -> MessageOut:
    if not body.text.strip() and not body.audio_key:
        raise bad_request("empty_message", "Send text or a voice note")
    if body.audio_key and body.audio_key.split("/")[1:2] != [str(user.id)]:
        raise bad_request("invalid_key", "Voice note key does not belong to you")
    thread = door_openers.get_thread_for(db, user, thread_id)
    message = door_openers.post_message(db, providers, settings, thread, user, text=body.text.strip(),
                                        audio_key=body.audio_key)
    db.commit()
    return MessageOut.model_validate(message)


@router.get("/webhooks/whatsapp", response_class=PlainTextResponse, include_in_schema=False)
def whatsapp_verify(settings: SettingsDep, mode: str = Query("", alias="hub.mode"),
                    token: str = Query("", alias="hub.verify_token"), challenge: str = Query("", alias="hub.challenge")):
    if mode == "subscribe" and token == settings.whatsapp_verify_token:
        return PlainTextResponse(challenge)
    raise AppError(403, "forbidden", "Verification token mismatch")


@router.post("/webhooks/whatsapp", include_in_schema=False)
async def whatsapp_inbound(request: Request) -> dict:
    body = await request.body()
    providers = request.app.state.providers
    if not providers.whatsapp.verify_signature(body, request.headers.get("x-hub-signature-256")):
        raise AppError(401, "invalid_signature", "Bad webhook signature")
    try:
        payload = json.loads(body)
    except ValueError as exc:
        raise bad_request("invalid_json", "Body is not JSON") from exc
    with request.app.state.sessionmaker() as db:
        stored = door_openers.handle_whatsapp(db, providers, request.app.state.settings, payload)
        db.commit()
    return {"stored": stored}
