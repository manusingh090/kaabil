import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import CreatedAtMixin, JSONType, new_id


class Mission(CreatedAtMixin, Base):
    __tablename__ = "missions"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    posted_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    steps: Mapped[list] = mapped_column(JSONType, default=list)
    skill_id: Mapped[str | None] = mapped_column(ForeignKey("skills.id"))
    pay_inr: Mapped[int] = mapped_column(Integer, default=0)
    district: Mapped[str] = mapped_column(String(80), index=True)
    status: Mapped[str] = mapped_column(String(12), default="open")  # open, closed


class MissionAttempt(CreatedAtMixin, Base):
    __tablename__ = "mission_attempts"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    mission_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("missions.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    photo_keys: Mapped[list] = mapped_column(JSONType, default=list)
    audio_key: Mapped[str | None] = mapped_column(String(300))
    transcript: Mapped[str] = mapped_column(Text, default="")
    ai_check: Mapped[dict] = mapped_column(JSONType, default=dict)
    teacher_status: Mapped[str] = mapped_column(String(12), default="pending")  # pending, approved, rejected
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str] = mapped_column(Text, default="")


class Credential(Base):
    __tablename__ = "credentials"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    attempt_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mission_attempts.id"))
    vc: Mapped[dict] = mapped_column(JSONType)
    signature: Mapped[str] = mapped_column(String(128))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
