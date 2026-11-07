"""Endpoints: POST /modules, GET /modules, GET /modules/{id}, POST /modules/{id}/process, POST /modules/{id}/publish,
POST /modules/{id}/buy, POST /webhooks/razorpay"""
import json
import uuid

from fastapi import APIRouter, BackgroundTasks, Request
from sqlalchemy import or_, select

from app.core.deps import DbDep, ProvidersDep, TeacherDep, UserDep
from app.core.errors import AppError, bad_request, conflict, forbidden
from app.core.roles import Role
from app.models import Module
from app.schemas.work import BuyOut, ModuleIn, ModuleOut
from app.services import modules

router = APIRouter(tags=["modules"])


@router.post("/modules", response_model=ModuleOut, status_code=201)
def create_module(body: ModuleIn, user: TeacherDep, db: DbDep) -> ModuleOut:
    if not body.transcript.strip() and not body.audio_key:
        raise bad_request("no_content", "Give a transcript or an audio_key")
    if body.audio_key and body.audio_key.split("/")[1:2] != [str(user.id)]:
        raise bad_request("invalid_key", "Audio key does not belong to you")
    module = Module(teacher_id=user.id, **body.model_dump())
    db.add(module)
    db.commit()
    return modules.module_out(db, module, user)


@router.get("/modules", response_model=list[ModuleOut])
def list_modules(user: UserDep, db: DbDep) -> list[ModuleOut]:
    query = select(Module).order_by(Module.created_at.desc())
    query = query.where(or_(Module.status == "published", Module.teacher_id == user.id)) if user.role != Role.ADMIN else query
    return [modules.module_out(db, m, user) for m in db.scalars(query)]


@router.get("/modules/{module_id}", response_model=ModuleOut)
def get_module(module_id: uuid.UUID, user: UserDep, db: DbDep) -> ModuleOut:
    module = modules.get_module(db, module_id)
    if module.status != "published" and module.teacher_id != user.id and user.role != Role.ADMIN:
        raise forbidden("Module is not published")
    return modules.module_out(db, module, user)


@router.post("/modules/{module_id}/process", response_model=ModuleOut, status_code=202)
def process(module_id: uuid.UUID, user: TeacherDep, db: DbDep, request: Request, tasks: BackgroundTasks) -> ModuleOut:
    module = modules.get_module(db, module_id)
    if module.teacher_id != user.id and user.role != Role.ADMIN:
        raise forbidden("Only the module's teacher can process it")
    if module.status == "processing":
        raise conflict("already_processing", "Module is already processing")
    module.status = "processing"
    db.commit()
    tasks.add_task(modules.process_module, request.app.state.sessionmaker, request.app.state.providers, module.id)
    return modules.module_out(db, module, user)


@router.post("/modules/{module_id}/publish", response_model=ModuleOut)
def publish(module_id: uuid.UUID, user: TeacherDep, db: DbDep) -> ModuleOut:
    module = modules.get_module(db, module_id)
    if module.teacher_id != user.id and user.role != Role.ADMIN:
        raise forbidden("Only the module's teacher can publish it")
    if module.status not in ("ready", "published"):
        raise conflict("not_ready", "Process the module before publishing")
    module.status = "published"
    db.commit()
    return modules.module_out(db, module, user)


@router.post("/modules/{module_id}/buy", response_model=BuyOut)
def buy(module_id: uuid.UUID, user: UserDep, db: DbDep, providers: ProvidersDep) -> BuyOut:
    module = modules.get_module(db, module_id)
    purchase = modules.buy(db, providers, module, user)
    db.commit()
    return BuyOut(purchase_id=purchase.id, order_id=purchase.order_id, provider=purchase.provider,
                  amount_inr=purchase.amount_inr, status=purchase.status, key_id=getattr(providers.payments, "key_id", None))


@router.post("/webhooks/razorpay", include_in_schema=False)
async def razorpay_webhook(request: Request) -> dict:
    body = await request.body()
    providers = request.app.state.providers
    if not providers.payments.verify_webhook(body, request.headers.get("x-razorpay-signature", "")):
        raise AppError(401, "invalid_signature", "Bad webhook signature")
    try:
        event = json.loads(body)
    except ValueError as exc:
        raise bad_request("invalid_json", "Body is not JSON") from exc
    with request.app.state.sessionmaker() as db:
        changed = modules.handle_razorpay_event(db, event)
        db.commit()
    return {"ok": True, "updated": changed}
