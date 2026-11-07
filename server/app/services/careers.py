"""Career GPS (3 fits + 2 wildcards) and Future Self (grounded answers)."""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import not_found
from app.models import Career, Course, Exam, Skill
from app.providers import Providers
from app.schemas.core import CareerCard, FutureSelfOut, RecommendOut, ScoreBreakdown
from app.services import scoring
from app.services.grounding import CitedSentence, GroundedAnswer, ground
from app.services.llm import LLMUnavailable, complete_json
from app.services.profiles import get_or_create_profile, refresh_embedding

PROMPTS = Path(__file__).resolve().parents[1] / "prompts"


def career_text(career: Career, skill_names: dict[str, str]) -> str:
    skills = ", ".join(skill_names.get(s, s) for s in career.skill_ids or [])
    return f"{career.title_en}. {career.title_hi}. Skills: {skills}"


def ensure_career_embeddings(db: Session, providers: Providers) -> list[Career]:
    """Embed careers that have no vector yet (or a vector from another embedder)."""
    careers = list(db.scalars(select(Career).order_by(Career.id)))
    stale = [c for c in careers if not c.embedding or len(c.embedding) != providers.embedder.dim]
    if stale:
        names = {s.id: s.name_en for s in db.scalars(select(Skill))}
        vectors = providers.embedder.embed([career_text(c, names) for c in stale])
        for career, vector in zip(stale, vectors):
            career.embedding = vector
        db.flush()
    return careers


def load_common_ids(data_dir: Path) -> list[str]:
    path = data_dir / "common_careers.json"
    try:
        return list(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return []


def _title_local(career: Career, lang: str) -> str:
    return {"hi": career.title_hi, "mr": career.title_mr}.get(lang) or career.title_en


def _card(s: scoring.Scored, lang: str) -> CareerCard:
    c = s.career
    return CareerCard(
        id=c.id, title=c.title_en, title_local=_title_local(c, lang), train_months=c.train_months,
        train_cost_inr=c.train_cost_inr, entry_wage_month_inr=c.entry_wage_month_inr,
        wage_5y_month_inr=c.wage_5y_month_inr, demand_tag=c.demand_tag, odds=scoring.odds_label(c), score=s.total,
        breakdown=ScoreBreakdown(similarity=s.similarity, demand=s.demand, reach=s.reach, wage=s.wage),
        reasons=scoring.reasons(s),
    )


def recommend(db: Session, providers: Providers, user_id: uuid.UUID, lang: str, data_dir: Path) -> RecommendOut:
    careers = ensure_career_embeddings(db, providers)
    profile = get_or_create_profile(db, user_id)
    if profile.embedding is None or len(profile.embedding) != providers.embedder.dim:
        refresh_embedding(db, providers, profile)
    fits, wildcards = scoring.recommend(
        careers, profile.embedding, profile.constraints, (profile.interests or {}).get("career_ids", []),
        load_common_ids(data_dir),
    )
    return RecommendOut(fits=[_card(s, lang) for s in fits], wildcards=[_card(s, lang) for s in wildcards])


# ---------------------------------------------------------------- Future Self

def _related(db: Session, career: Career) -> tuple[list[Course], list[Exam]]:
    skill_set = set(career.skill_ids or [])
    courses = sorted(
        (c for c in db.scalars(select(Course)) if skill_set & set(c.skill_ids or [])),
        key=lambda c: (-len(skill_set & set(c.skill_ids or [])), c.nsqf_level or 0, c.id),
    )[:3]
    exams = [e for e in db.scalars(select(Exam).order_by(Exam.id)) if career.id in (e.career_ids or [])][:2]
    return courses, exams


def _records(career: Career, courses: list[Course], exams: list[Exam]) -> list[tuple[str, str]]:
    recs = [(career.id, (
        f"Career {career.title_en} ({career.title_hi}): training {career.train_months} months, cost Rs {career.train_cost_inr}, "
        f"starting pay Rs {career.entry_wage_month_inr}/month, after 5 years Rs {career.wage_5y_month_inr}/month, "
        f"demand {career.demand_tag}, needs moving city: {'yes' if career.needs_migration else 'no'}."
    ))]
    recs += [(c.id, f"Course {c.title} by {c.provider}, {c.hours} hours, {c.url}") for c in courses]
    recs += [(e.id, f"Exam {e.name}: apply by {e.apply_by}, exam on {e.exam_date}") for e in exams]
    return recs


def _template_answer(career: Career, courses: list[Course], exams: list[Exam], lang: str) -> list[CitedSentence]:
    hi = lang in ("hi", "mr")
    title = (career.title_hi if hi else "") or career.title_en
    out: list[CitedSentence] = []
    if career.train_months is not None and career.train_cost_inr is not None:
        text = (f"{title} बनने के लिए लगभग {career.train_months} महीने की ट्रेनिंग लगती है, खर्च करीब ₹{career.train_cost_inr}।"
                if hi else f"Becoming a {title} takes about {career.train_months} months of training and costs about Rs {career.train_cost_inr}.")
        out.append(CitedSentence(text=text, cites=[career.id]))
    if career.entry_wage_month_inr is not None and career.wage_5y_month_inr is not None:
        text = (f"शुरुआत में करीब ₹{career.entry_wage_month_inr} महीना, और 5 साल बाद करीब ₹{career.wage_5y_month_inr} महीना मिल सकता है।"
                if hi else f"You can start at about Rs {career.entry_wage_month_inr} a month and earn about Rs {career.wage_5y_month_inr} a month after 5 years.")
        out.append(CitedSentence(text=text, cites=[career.id]))
    if courses:
        c = courses[0]
        hours_hi = f", {c.hours} घंटे" if c.hours else ""
        hours_en = f", {c.hours} hours" if c.hours else ""
        text = (f"आप {c.title} ({c.provider}{hours_hi}) से शुरुआत कर सकते हैं।" if hi
                else f"You can start with {c.title} ({c.provider}{hours_en}).")
        out.append(CitedSentence(text=text, cites=[c.id]))
    if exams and exams[0].apply_by:
        e = exams[0]
        text = f"{e.name} के लिए {e.apply_by} तक आवेदन करें।" if hi else f"Apply for {e.name} by {e.apply_by}."
        out.append(CitedSentence(text=text, cites=[e.id]))
    return out


def future_self(db: Session, providers: Providers, career_id: str, question: str, lang: str) -> FutureSelfOut:
    career = db.get(Career, career_id)
    if career is None:
        raise not_found("Career")
    courses, exams = _related(db, career)
    records = _records(career, courses, exams)
    allowed = {rid for rid, _ in records}
    prompt = (PROMPTS / "future_self.txt").read_text(encoding="utf-8").format(
        lang=lang, records="\n".join(f"[{rid}] {text}" for rid, text in records), question=question
    )
    try:
        answer = complete_json(providers.llm, db, "future_self", prompt, GroundedAnswer)
        sentences, used_fallback = ground(answer, allowed, lang)
        return FutureSelfOut(sentences=sentences, fallback=used_fallback, source="llm", record_ids=sorted(allowed))
    except LLMUnavailable:
        sentences, used_fallback = ground(GroundedAnswer(sentences=_template_answer(career, courses, exams, lang)), allowed, lang)
        return FutureSelfOut(sentences=sentences, fallback=used_fallback, source="template", record_ids=sorted(allowed))
