"""Teacher modules: record a lesson, AI splits it into micro lessons + quiz + Marathi translation, sell it."""
from __future__ import annotations

import logging
import re
import uuid
from pathlib import Path

from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import AppError, conflict, forbidden, not_found
from app.core.roles import Role
from app.models import Lesson, Module, Purchase, User
from app.providers import Providers
from app.schemas.work import LessonOut, ModuleOut
from app.services import audit, speech, wallet
from app.services.bhashini import BhashiniError
from app.services.llm import LLMUnavailable, complete_json
from app.services.payments import PaymentError
from app.services.skill_tagger import sentences

log = logging.getLogger("kaabil.modules")
PROMPTS = Path(__file__).resolve().parents[1] / "prompts"
TRANSLATE_TO = "mr"


class QuizItem(BaseModel):
    question: str
    options: list[str] = Field(min_length=2, max_length=4)
    answer_idx: int = Field(ge=0, le=3)


class MicroLesson(BaseModel):
    title: str
    text: str
    quiz: list[QuizItem] = Field(default_factory=list, max_length=2)


class LessonSplit(BaseModel):
    lessons: list[MicroLesson] = Field(min_length=1, max_length=6)


class Translation(BaseModel):
    texts: list[str]


# ---------------------------------------------------------------- deterministic fallback

def fallback_split(transcript: str) -> LessonSplit:
    parts = sentences(transcript) or [transcript.strip()]
    n = min(max(len(parts) // 3, 1), 6)
    size = -(-len(parts) // n)
    lessons = []
    for i in range(n):
        chunk = parts[i * size:(i + 1) * size]
        if not chunk:
            continue
        text = " ".join(chunk)
        title = " ".join(chunk[0].split()[:6])
        lessons.append(MicroLesson(title=title, text=text, quiz=_cloze(chunk, parts)))
    return LessonSplit(lessons=lessons or [MicroLesson(title="Lesson", text=transcript.strip() or "-")])


def _cloze(chunk: list[str], all_parts: list[str]) -> list[QuizItem]:
    """Fill-in-the-blank from the teacher's own words: blank the longest word, distractors from elsewhere."""
    words = [w for w in re.findall(r"[\wऀ-ॿ]+", " ".join(chunk)) if len(w) > 3]
    if not words:
        return []
    answer = max(words, key=len)
    pool = [w for w in re.findall(r"[\wऀ-ॿ]+", " ".join(all_parts)) if len(w) > 3 and w != answer]
    distractors = list(dict.fromkeys(sorted(pool, key=len, reverse=True)))[:2]
    if len(distractors) < 1:
        return []
    sentence = next(s for s in chunk if answer in s)
    options = sorted([answer, *distractors])
    return [QuizItem(question=sentence.replace(answer, "____", 1), options=options, answer_idx=options.index(answer))]


# ---------------------------------------------------------------- processing (runs as a background task)

def _translate(db: Session, providers: Providers, texts: list[str], source: str) -> list[str] | None:
    if providers.bhashini.configured:
        try:
            return [providers.bhashini.translate(t, source, TRANSLATE_TO) for t in texts]
        except BhashiniError as exc:
            log.warning("BHASHINI translation failed, trying LLM: %s", exc)
    prompt = (f"Translate each text from language '{source}' to Marathi (mr). Keep meaning simple and faithful. "
              f"Return the same number of texts in the same order.\n\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(texts)))
    try:
        out = complete_json(providers.llm, db, "translate", prompt, Translation)
        return out.texts if len(out.texts) == len(texts) else None
    except LLMUnavailable:
        return None


def process_module(make_session: sessionmaker, providers: Providers, module_id: uuid.UUID) -> None:
    with make_session() as db:
        module = db.get(Module, module_id)
        if module is None:
            return
        try:
            if not module.transcript.strip():
                if not module.audio_key:
                    raise AppError(400, "no_content", "Module has neither a transcript nor audio")
                audio = providers.storage.get(module.audio_key)
                module.transcript, _ = speech.transcribe(providers.asr, audio, module.audio_key, module.lang)
            prompt = (PROMPTS / "lessons.txt").read_text(encoding="utf-8").format(lang=module.lang, transcript=module.transcript)
            try:
                split = complete_json(providers.llm, db, "lessons", prompt, LessonSplit)
            except LLMUnavailable:
                split = fallback_split(module.transcript)
            db.execute(delete(Lesson).where(Lesson.module_id == module.id))
            for idx, lesson in enumerate(split.lessons):
                db.add(Lesson(module_id=module.id, idx=idx, lang=module.lang, title=lesson.title, text=lesson.text,
                              quiz=[q.model_dump() for q in lesson.quiz]))
            if module.lang != TRANSLATE_TO:
                translated = _translate(db, providers, [l.text for l in split.lessons], module.lang)
                if translated:
                    for idx, (lesson, text) in enumerate(zip(split.lessons, translated)):
                        db.add(Lesson(module_id=module.id, idx=idx, lang=TRANSLATE_TO, title=lesson.title, text=text, quiz=[]))
            module.status, module.process_error = "ready", ""
        except Exception as exc:  # noqa: BLE001 - surface any failure on the module itself
            db.rollback()
            module = db.get(Module, module_id)
            module.status, module.process_error = "failed", str(exc)[:500]
        db.commit()


# ---------------------------------------------------------------- reads and purchases

def get_module(db: Session, module_id: uuid.UUID) -> Module:
    module = db.get(Module, module_id)
    if module is None:
        raise not_found("Module")
    return module


def has_access(db: Session, module: Module, user: User) -> bool:
    if module.price_inr == 0 or user.id == module.teacher_id or user.role == Role.ADMIN:
        return True
    return db.scalar(select(Purchase).where(Purchase.module_id == module.id, Purchase.buyer_id == user.id,
                                            Purchase.status == "paid")) is not None


def module_out(db: Session, module: Module, user: User) -> ModuleOut:
    unlocked = has_access(db, module, user)
    lessons = list(db.scalars(select(Lesson).where(Lesson.module_id == module.id).order_by(Lesson.lang, Lesson.idx))) if unlocked else []
    return ModuleOut(id=module.id, teacher_id=module.teacher_id, title=module.title, lang=module.lang,
                     price_inr=module.price_inr, status=module.status, process_error=module.process_error,
                     created_at=module.created_at, locked=not unlocked, lessons=[LessonOut.model_validate(l) for l in lessons])


def _mark_paid(db: Session, purchase: Purchase, payment_id: str | None) -> None:
    if purchase.status == "paid":
        return
    purchase.status, purchase.payment_id = "paid", payment_id
    module = db.get(Module, purchase.module_id)
    teacher = db.get(User, module.teacher_id)
    if purchase.amount_inr > 0 and teacher is not None:
        wallet.credit_earning(db, teacher, purchase.amount_inr, f"purchase:{purchase.id}", f"Sale of {module.title}")
    audit.record(db, purchase.buyer_id, "module.purchased", str(module.id), amount_inr=purchase.amount_inr)


def buy(db: Session, providers: Providers, module: Module, buyer: User) -> Purchase:
    if module.status != "published":
        raise conflict("not_published", "Module is not published")
    if buyer.id == module.teacher_id:
        raise forbidden("You own this module")
    existing = db.scalar(select(Purchase).where(Purchase.module_id == module.id, Purchase.buyer_id == buyer.id,
                                                Purchase.status == "paid"))
    if existing is not None:
        return existing
    if module.price_inr == 0:
        purchase = Purchase(module_id=module.id, buyer_id=buyer.id, provider="free", order_id=f"free_{uuid.uuid4().hex[:16]}",
                            amount_inr=0, status="created")
        db.add(purchase)
        db.flush()
        _mark_paid(db, purchase, None)
        return purchase
    try:
        order = providers.payments.create_order(module.price_inr, f"module:{module.id}")
    except PaymentError as exc:
        raise AppError(503, "payment_unavailable", str(exc)) from exc
    purchase = Purchase(module_id=module.id, buyer_id=buyer.id, provider=order.provider, order_id=order.order_id,
                        amount_inr=order.amount_inr, status="created")
    db.add(purchase)
    db.flush()
    if order.status == "paid":
        _mark_paid(db, purchase, None)
    return purchase


def handle_razorpay_event(db: Session, event: dict) -> bool:
    """payment.captured / order.paid mark the matching purchase paid. Returns True if a purchase changed."""
    if event.get("event") not in ("payment.captured", "order.paid"):
        return False
    payment = ((event.get("payload") or {}).get("payment") or {}).get("entity") or {}
    order_id = payment.get("order_id") or (((event.get("payload") or {}).get("order") or {}).get("entity") or {}).get("id")
    purchase = db.scalar(select(Purchase).where(Purchase.order_id == order_id)) if order_id else None
    if purchase is None or purchase.status == "paid":
        return False
    _mark_paid(db, purchase, payment.get("id"))
    return True
