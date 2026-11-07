"""Load reference data from data/ into the database (used by scripts/seed.py and the admin review queue).

CSV conventions: list columns (skill_ids, career_ids, synonyms) are separated by ';'. Booleans are true/false.
"""
from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path

from sqlalchemy import Boolean, Date, Integer
from sqlalchemy.orm import Session

from app.models import Career, Course, Exam, Scheme, Skill
from app.services import rules

LIST_COLUMNS = {"skill_ids", "career_ids", "synonyms", "documents", "facts_needed"}
CSV_FILES = {"skills_dictionary.csv": Skill, "careers.csv": Career, "courses.csv": Course, "exams.csv": Exam}


def coerce_row(model, raw: dict) -> dict:
    """Convert strings from CSV / JSON into column types. Unknown keys are dropped."""
    columns = {c.key: c for c in model.__table__.columns}
    out = {}
    for key, value in raw.items():
        column = columns.get(key)
        if column is None or key == "updated_at":
            continue
        if isinstance(value, str):
            value = value.strip()
            if key in LIST_COLUMNS:
                value = [v.strip() for v in value.split(";") if v.strip()]
            elif value == "":
                value = None
            elif isinstance(column.type, Integer):
                value = int(float(value))
            elif isinstance(column.type, Boolean):
                value = value.lower() in ("true", "1", "yes", "y")
            elif isinstance(column.type, Date):
                value = date.fromisoformat(value)
        if value is None and not column.nullable and column.default is None:
            continue
        out[key] = value
    return out


def _upsert(db: Session, model, row: dict) -> None:
    existing = db.get(model, row["id"])
    if existing is None:
        db.add(model(**row))
    else:
        for key, value in row.items():
            setattr(existing, key, value)


def load_data_dir(db: Session, data_dir: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    for filename, model in CSV_FILES.items():
        path = data_dir / filename
        if not path.is_file():
            continue
        with path.open(encoding="utf-8", newline="") as fh:
            rows = [coerce_row(model, r) for r in csv.DictReader(fh) if (r.get("id") or "").strip()]
        for row in rows:
            _upsert(db, model, row)
        counts[model.__tablename__] = len(rows)
        db.flush()
    schemes_path = data_dir / "schemes.json"
    if schemes_path.is_file():
        schemes = json.loads(schemes_path.read_text(encoding="utf-8"))
        for raw in schemes:
            rules.validate_rule(raw["rule"])
            raw = {k: (date.fromisoformat(v) if k in ("deadline", "last_checked") and isinstance(v, str) else v)
                   for k, v in raw.items()}
            _upsert(db, Scheme, coerce_row(Scheme, raw))
        counts["schemes"] = len(schemes)
    db.flush()
    return counts
