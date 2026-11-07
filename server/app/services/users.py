from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.security import encrypt_field, hash_phone, normalize_phone
from app.models import User


def find_by_phone(db: Session, phone: str, settings: Settings) -> User | None:
    return db.scalar(select(User).where(User.phone_hash == hash_phone(phone, settings)))


def create_user(db: Session, settings: Settings, *, phone: str, role: str, name: str = "", **fields) -> User:
    user = User(role=role, name=name, phone_hash=hash_phone(phone, settings),
                phone_enc=encrypt_field(normalize_phone(phone), settings), **fields)
    db.add(user)
    db.flush()
    return user
