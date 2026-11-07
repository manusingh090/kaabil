import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import CreatedAtMixin, JSONType, new_id, utcnow


class Profile(Base):
    __tablename__ = "profiles"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    facts: Mapped[dict] = mapped_column(JSONType, default=dict)
    skills: Mapped[list] = mapped_column(JSONType, default=list)  # [{skill_id, quote, confidence}]
    interests: Mapped[dict] = mapped_column(JSONType, default=dict)  # {career_ids: [], text: ""}
    constraints: Mapped[dict] = mapped_column(JSONType, default=dict)  # {budget_inr, can_migrate, max_train_months, weekly_hours}
    embedding: Mapped[list | None] = mapped_column(JSONType)
    source: Mapped[str] = mapped_column(String(24), default="manual")  # llm, offline_tagger, manual
    version: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Plan(CreatedAtMixin, Base):
    __tablename__ = "plans"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    career_id: Mapped[str] = mapped_column(ForeignKey("careers.id"))
    weeks: Mapped[list] = mapped_column(JSONType, default=list)
