"""Endpoints: POST /beckn/search, POST /beckn/on_search (Beckn-style discovery; unauthenticated, unsigned for the PoC)"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Request

from app.models import Event, User
from app.services import beckn

router = APIRouter(prefix="/beckn", tags=["beckn"])


@router.post("/search")
async def search(request: Request, tasks: BackgroundTasks) -> dict:
    body = await request.json()
    context = body.get("context") or {}
    if context.get("action") not in (None, "search"):
        return beckn.nack("context.action must be 'search'")
    intent = ((body.get("message") or {}).get("intent") or {})
    query = ((intent.get("item") or {}).get("descriptor") or {}).get("name", "")
    location = ((intent.get("fulfillment") or {}).get("end") or {}).get("location") or {}
    district = (location.get("city") or {}).get("name")
    with request.app.state.sessionmaker() as db:
        catalog = beckn.build_catalog(db, query, district)
    settings = request.app.state.settings
    payload = beckn.on_search_payload(context, catalog, f"{settings.public_base_url}/beckn")
    if context.get("bap_uri"):
        tasks.add_task(beckn.send_on_search, context["bap_uri"], payload)
    return {**beckn.ack(), "on_search": payload if not context.get("bap_uri") else None}


@router.post("/on_search")
async def on_search(request: Request) -> dict:
    """BAP side: store catalogs other BPPs send us (visible to admins in the events table)."""
    body = await request.json()
    with request.app.state.sessionmaker() as db:
        admin = db.query(User).filter(User.role == "admin").first()
        if admin is not None:
            db.add(Event(id=uuid.uuid4(), user_id=admin.id, type="beckn.on_search", payload=body,
                         created_at=datetime.now(timezone.utc), status="stored"))
            db.commit()
    return beckn.ack()
