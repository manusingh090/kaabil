import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import CreatedAtMixin, new_id


class School(CreatedAtMixin, Base):
    __tablename__ = "schools"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(160))
    district: Mapped[str] = mapped_column(String(80), index=True)
    udise_code: Mapped[str | None] = mapped_column(String(20), unique=True)


class User(CreatedAtMixin, Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    role: Mapped[str] = mapped_column(String(16), index=True)
    # Only for role=partner: panchayat, ngo, employer (app.core.roles.PartnerType). Decides capabilities.
    partner_type: Mapped[str | None] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(120), default="")
    phone_hash: Mapped[str] = mapped_column(String(64), unique=True)
    # Fernet ciphertext. Never serialized in any response schema.
    phone_enc: Mapped[str | None] = mapped_column(Text)
    lang: Mapped[str] = mapped_column(String(8), default="hi")
    dob: Mapped[date | None] = mapped_column(Date)
    district: Mapped[str | None] = mapped_column(String(80), index=True)
    school_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("schools.id"))
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    guardian_consent: Mapped[bool] = mapped_column(Boolean, default=False)


class Classroom(CreatedAtMixin, Base):
    __tablename__ = "classes"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    school_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schools.id"), index=True)
    grade: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(8), default="A")
    teacher_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)


class Enrolment(Base):
    __tablename__ = "enrolments"
    class_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("classes.id"), primary_key=True)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)


class Consent(Base):
    __tablename__ = "consents"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(24))  # app_use, voice, data_share, guardian
    granted_by: Mapped[str] = mapped_column(String(16))  # self, guardian, teacher
    audio_key: Mapped[str | None] = mapped_column(String(300))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Mentor(CreatedAtMixin, Base):
    __tablename__ = "mentors"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    workplace: Mapped[str] = mapped_column(String(160), default="")
    city: Mapped[str] = mapped_column(String(80), default="")
    invited_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    join_code: Mapped[str] = mapped_column(String(12), unique=True)
    verified_by: Mapped[str | None] = mapped_column(String(16))  # "otp"
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    whatsapp_opt_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
