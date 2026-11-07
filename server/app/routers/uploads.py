"""Endpoints: POST /uploads/sign, PUT /uploads/local/{key} (dev storage), GET /uploads/object"""
import uuid

from fastapi import APIRouter, Request, Response
from sqlalchemy import select

from app.core.deps import DbDep, ProvidersDep, UserDep
from app.core.errors import AppError, forbidden, not_found
from app.models import Message, Thread
from app.schemas.core import SignUploadIn, SignUploadOut
from app.services.classes import can_act_for_student
from app.services.storage import LocalStorage, StorageError, check_key, new_key

router = APIRouter(prefix="/uploads", tags=["uploads"])
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


@router.post("/sign", response_model=SignUploadOut)
def sign_upload(body: SignUploadIn, user: UserDep, providers: ProvidersDep) -> SignUploadOut:
    key = new_key(body.kind, user.id, body.ext)
    try:
        signed = providers.storage.sign_upload(key, body.content_type)
    except StorageError as exc:
        raise AppError(503, "provider_unavailable", str(exc)) from exc
    return SignUploadOut(**signed.__dict__)


@router.put("/local/{key:path}", status_code=204, include_in_schema=False)
async def put_local(key: str, exp: int, sig: str, request: Request) -> Response:
    storage = request.app.state.providers.storage
    if not isinstance(storage, LocalStorage):
        raise not_found("Upload endpoint")
    check_key(key)
    if not storage.verify_upload(key, exp, sig):
        raise AppError(403, "invalid_signature", "Upload URL is invalid or expired")
    body = await request.body()
    if len(body) > MAX_UPLOAD_BYTES:
        raise AppError(413, "too_large", "File is larger than 20 MB")
    storage.put(key, body, request.headers.get("content-type", "application/octet-stream"))
    return Response(status_code=204)


def _may_read(db, user, key: str) -> bool:
    parts = key.split("/")
    try:
        owner_id = uuid.UUID(parts[1])
    except (IndexError, ValueError):
        return False
    if can_act_for_student(db, user, owner_id):
        return True
    thread_ids = select(Message.thread_id).where(Message.audio_key == key)
    threads = db.scalars(select(Thread).where(Thread.id.in_(thread_ids)))
    return any(user.id in (t.student_id, t.mentor_id, t.teacher_id) for t in threads)


@router.get("/object")
def get_object(key: str, user: UserDep, db: DbDep, providers: ProvidersDep) -> Response:
    check_key(key)
    if not _may_read(db, user, key):
        raise forbidden("You cannot read this file")
    try:
        data = providers.storage.get(key)
    except StorageError as exc:
        raise not_found("File") from exc
    media = "audio/mpeg" if key.startswith("audio/") else "image/jpeg"
    return Response(content=data, media_type=media)
