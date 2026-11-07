"""Content packs: a zip of catalog rows (and prompts) changed since a timestamp, for offline phones."""
from __future__ import annotations

import io
import json
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Career, Course, Exam, Scheme, Skill

PROMPTS = Path(__file__).resolve().parents[1] / "prompts"
TABLES = {"careers": Career, "courses": Course, "exams": Exam, "schemes": Scheme, "skills": Skill}
EXCLUDE = {"embedding"}


def _row(obj) -> dict:
    out = {}
    for column in obj.__table__.columns:
        if column.key in EXCLUDE:
            continue
        value = getattr(obj, column.key)
        out[column.key] = value.isoformat() if isinstance(value, (date, datetime)) else value
    return out


def build(db: Session, since: datetime | None) -> bytes:
    if since is not None and since.tzinfo is None:
        since = since.replace(tzinfo=timezone.utc)
    buffer = io.BytesIO()
    counts = {}
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, model in TABLES.items():
            query = select(model).order_by(model.id)
            if since is not None:
                query = query.where(model.updated_at > since)
            rows = [_row(r) for r in db.scalars(query)]
            counts[name] = len(rows)
            zf.writestr(f"{name}.json", json.dumps(rows, ensure_ascii=False))
        prompts = sorted([*PROMPTS.glob("*.txt"), *PROMPTS.glob("*.json")])  # incl. the offline Kahani question bank
        for path in prompts:
            zf.writestr(f"prompts/{path.name}", path.read_text(encoding="utf-8"))
        zf.writestr("manifest.json", json.dumps({
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "since": since.isoformat() if since else None,
            "counts": counts,
            "prompts": [p.name for p in prompts],
        }))
    return buffer.getvalue()
