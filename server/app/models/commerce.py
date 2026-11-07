"""Teacher modules marketplace and the wallet ledger."""
import uuid

from sqlalchemy import ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import CreatedAtMixin, JSONType, new_id


class Module(CreatedAtMixin, Base):
    __tablename__ = "modules"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    teacher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    lang: Mapped[str] = mapped_column(String(8), default="hi")
    price_inr: Mapped[int] = mapped_column(Integer, default=0)
    audio_key: Mapped[str | None] = mapped_column(String(300))
    transcript: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(12), default="draft")  # draft, processing, ready, published, failed
    process_error: Mapped[str] = mapped_column(Text, default="")


class Lesson(Base):
    __tablename__ = "lessons"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    module_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("modules.id"), index=True)
    idx: Mapped[int] = mapped_column(Integer)
    lang: Mapped[str] = mapped_column(String(8))
    title: Mapped[str] = mapped_column(String(200), default="")
    text: Mapped[str] = mapped_column(Text)
    quiz: Mapped[list] = mapped_column(JSONType, default=list)  # [{question, options[], answer_idx}]


class Purchase(CreatedAtMixin, Base):
    __tablename__ = "purchases"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    module_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("modules.id"), index=True)
    buyer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    provider: Mapped[str] = mapped_column(String(16))  # mock, razorpay
    order_id: Mapped[str] = mapped_column(String(64), unique=True)
    payment_id: Mapped[str | None] = mapped_column(String(64))
    amount_inr: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12), default="created")  # created, paid, failed


class WalletEntry(CreatedAtMixin, Base):
    __tablename__ = "wallet_ledger"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    amount_inr: Mapped[int] = mapped_column(Integer)  # positive = earned, negative = paid out
    kind: Mapped[str] = mapped_column(String(12))  # credit, earning, payout
    ref: Mapped[str] = mapped_column(String(120), default="")
    provider: Mapped[str] = mapped_column(String(16), default="credit")  # credit, mock, razorpayx
    detail: Mapped[dict] = mapped_column(JSONType, default=dict)
    note: Mapped[str] = mapped_column(Text, default="")
