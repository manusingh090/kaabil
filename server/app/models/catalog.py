"""Reference data loaded from data/ and shipped to phones in content packs."""
from datetime import date

from sqlalchemy import Boolean, Date, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import JSONType, UpdatedAtMixin


class Skill(UpdatedAtMixin, Base):
    __tablename__ = "skills"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name_en: Mapped[str] = mapped_column(String(120))
    name_hi: Mapped[str] = mapped_column(String(120), default="")
    name_mr: Mapped[str] = mapped_column(String(120), default="")
    synonyms: Mapped[list] = mapped_column(JSONType, default=list)


class Career(UpdatedAtMixin, Base):
    __tablename__ = "careers"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    nco_code: Mapped[str] = mapped_column(String(16), default="")
    title_en: Mapped[str] = mapped_column(String(160))
    title_hi: Mapped[str] = mapped_column(String(160), default="")
    title_mr: Mapped[str] = mapped_column(String(160), default="")
    nsqf_level: Mapped[int | None] = mapped_column(Integer)
    skill_ids: Mapped[list] = mapped_column(JSONType, default=list)
    train_months: Mapped[int | None] = mapped_column(Integer)
    train_cost_inr: Mapped[int | None] = mapped_column(Integer)
    entry_wage_month_inr: Mapped[int | None] = mapped_column(Integer)
    wage_5y_month_inr: Mapped[int | None] = mapped_column(Integer)
    needs_migration: Mapped[bool] = mapped_column(Boolean, default=False)
    demand_tag: Mapped[str] = mapped_column(String(8), default="medium")  # high, medium, low
    source_url: Mapped[str] = mapped_column(Text, default="")
    # Embedding vector as a JSON list (cosine computed in Python; see docs/server-design.md).
    embedding: Mapped[list | None] = mapped_column(JSONType)


class Course(UpdatedAtMixin, Base):
    __tablename__ = "courses"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider: Mapped[str] = mapped_column(String(24))  # SWAYAM, DIKSHA, SkillIndia
    title: Mapped[str] = mapped_column(String(240))
    url: Mapped[str] = mapped_column(Text, default="")
    hours: Mapped[int | None] = mapped_column(Integer)
    nsqf_level: Mapped[int | None] = mapped_column(Integer)
    skill_ids: Mapped[list] = mapped_column(JSONType, default=list)


class Exam(UpdatedAtMixin, Base):
    __tablename__ = "exams"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    career_ids: Mapped[list] = mapped_column(JSONType, default=list)
    apply_by: Mapped[date | None] = mapped_column(Date)
    exam_date: Mapped[date | None] = mapped_column(Date)
    url: Mapped[str] = mapped_column(Text, default="")


class Scheme(UpdatedAtMixin, Base):
    __tablename__ = "schemes"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(240))
    benefit_inr: Mapped[int] = mapped_column(Integer, default=0)
    rule: Mapped[dict] = mapped_column(JSONType)
    facts_needed: Mapped[list] = mapped_column(JSONType, default=list)
    documents: Mapped[list] = mapped_column(JSONType, default=list)
    deadline: Mapped[date | None] = mapped_column(Date)
    apply_url: Mapped[str] = mapped_column(Text, default="")
    source_url: Mapped[str] = mapped_column(Text, default="")
    last_checked: Mapped[date | None] = mapped_column(Date)
    version: Mapped[int] = mapped_column(Integer, default=1)
