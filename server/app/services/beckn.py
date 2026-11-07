"""Beckn-style discovery: our server acts as a BPP for listings and courses.

search -> immediate ACK, then on_search is POSTed to the caller's bap_uri with the catalog.
Request signing (Beckn auth headers) is out of scope for the PoC.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Course, Listing

log = logging.getLogger("kaabil.beckn")
BPP_ID = "kaabil.bpp"


def ack() -> dict:
    return {"message": {"ack": {"status": "ACK"}}}


def nack(reason: str) -> dict:
    return {"message": {"ack": {"status": "NACK"}}, "error": {"type": "CONTEXT-ERROR", "message": reason}}


def build_catalog(db: Session, query: str, district: str | None) -> dict:
    q = (query or "").casefold()
    listings = [l for l in db.scalars(select(Listing).where(Listing.status == "open"))
                if (not q or q in l.title.casefold()) and (not district or l.district.casefold() == district.casefold())]
    courses = [c for c in db.scalars(select(Course)) if not q or q in c.title.casefold()]
    return {
        "descriptor": {"name": "Kaabil"},
        "providers": [
            {"id": "kaabil-listings", "descriptor": {"name": "Kaabil partner listings"},
             "items": [{"id": str(l.id), "descriptor": {"name": l.title, "short_desc": l.type},
                        "price": {"currency": "INR", "value": str(l.stipend_inr or 0)},
                        "location_ids": [l.district]} for l in listings[:50]]},
            {"id": "kaabil-courses", "descriptor": {"name": "Courses (SWAYAM, DIKSHA, Skill India)"},
             "items": [{"id": c.id, "descriptor": {"name": c.title, "short_desc": c.provider},
                        "tags": [{"code": "url", "value": c.url}]} for c in courses[:50]]},
        ],
    }


def on_search_payload(context: dict, catalog: dict, bpp_uri: str) -> dict:
    return {
        "context": {**context, "action": "on_search", "bpp_id": BPP_ID, "bpp_uri": bpp_uri,
                    "message_id": context.get("message_id") or str(uuid.uuid4()),
                    "timestamp": datetime.now(timezone.utc).isoformat()},
        "message": {"catalog": catalog},
    }


def send_on_search(bap_uri: str, payload: dict) -> None:
    try:
        httpx.post(bap_uri.rstrip("/") + "/on_search", json=payload, timeout=15).raise_for_status()
    except httpx.HTTPError as exc:
        log.warning("on_search callback to %s failed: %s", bap_uri, exc)
