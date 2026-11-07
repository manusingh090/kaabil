"""Kahani: adaptive next question (POST /kahani/next, docs/ai_voice_plan.md).

The AI writes the next question from what the student just said; a validator keeps it on the topic checklist and away
from sensitive subjects. When the AI is unavailable (LLM_PROVIDER=fake or failure) the backup question bank is used,
the same bank phones use offline.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Skill
from app.providers import Providers
from app.services.llm import LLMUnavailable, complete_json
from app.services.pii import strip_pii
from app.services.skill_tagger import tag_skills

PROMPTS = Path(__file__).resolve().parents[1] / "prompts"
TOPICS: tuple[str, ...] = ("interests", "strengths", "subjects", "family_work", "place", "hopes")
Topic = Literal["interests", "strengths", "subjects", "family_work", "place", "hopes"]
MAX_TURNS = 8
MIN_TURNS_BEFORE_DONE = 4
MAX_QUESTION_CHARS = 160
SAFE_FACT_KEYS = {"class", "subjects", "place", "family_work", "interests", "hopes", "strengths"}
# Kahani never asks about these; they belong only in Haq, with consent.
_W = r"[\wऀ-ॿ]"
SENSITIVE = re.compile(
    rf"(?<!{_W})(?:castes?|jaati|jati|religions?|dharma?|income|salary|kamai|paisa|paise|rupaye|rupees?|money|"
    rf"जाति|धर्म|आय|आमदनी|कमाई|पैसा|पैसे|रुपये|रुपया|वेतन|तनख़्वाह|तनख्वाह)(?!{_W})",
    re.IGNORECASE,
)


class KahaniTurn(BaseModel):
    question: str
    answer: str = Field("", description="Transcript of the student's answer; empty for the question being answered now")


class KahaniStep(BaseModel):
    """What the AI must return."""

    question: str | None = None
    topic: Topic | None = None
    done: bool = False
    covered_topics: list[Topic] = Field(default_factory=list)
    facts: dict[str, str] = Field(default_factory=dict)


class KahaniNextResponse(BaseModel):
    transcript: str = Field(description="Server transcript of the latest answer")
    question: str | None = Field(description="Next question in the student's language; null when done")
    topic: Topic | None = Field(None, description="Checklist topic the next question is aimed at")
    done: bool = Field(description="True when enough is known to build the Kaabil Card")
    known: dict = Field(description="Facts and skills gathered so far")
    missing_topics: list[str]
    source: Literal["llm", "question_bank"]


@lru_cache
def question_bank() -> dict[str, dict[str, list[str]]]:
    data = json.loads((PROMPTS / "kahani_questions.json").read_text(encoding="utf-8"))
    return {lang: topics for lang, topics in data.items() if not lang.startswith("_")}


def welcome_question(lang: str) -> str:
    return question_bank()[lang]["interests"][0]


def merge_latest(history: list[KahaniTurn], answer: str) -> list[KahaniTurn]:
    """The latest answer fills the pending question (last turn with an empty answer), else becomes its own turn."""
    turns = [KahaniTurn(question=t.question, answer=t.answer) for t in history]
    if not answer:
        return [t for t in turns if t.answer.strip()]
    if turns and not turns[-1].answer.strip():
        turns[-1].answer = answer
    else:
        turns.append(KahaniTurn(question="", answer=answer))
    return [t for t in turns if t.answer.strip()]


def covered_from_bank(turns: list[KahaniTurn], lang: str) -> list[str]:
    """Bank questions map to their topic; any other answered turn covers the next topic in checklist order."""
    bank = question_bank().get(lang, {})
    lookup = {q: topic for topic, qs in bank.items() for q in qs}
    covered: list[str] = []
    for turn in turns:
        topic = lookup.get(turn.question.strip())
        if topic is None:
            topic = next((t for t in TOPICS if t not in covered), None)
        if topic and topic not in covered:
            covered.append(topic)
    return covered


def _bank_question(lang: str, topic: str, turn_count: int) -> str:
    options = question_bank()[lang][topic]
    return options[turn_count % len(options)]


def _valid_question(text: str | None) -> bool:
    return bool(text and text.strip()) and len(text) <= MAX_QUESTION_CHARS and not SENSITIVE.search(text)


def next_step(db: Session, providers: Providers, lang: str, history: list[KahaniTurn], transcript: str) -> KahaniNextResponse:
    turns = merge_latest(history, strip_pii(transcript.strip()))
    covered = covered_from_bank(turns, lang)
    answers = "\n".join(t.answer for t in turns)
    known: dict = {
        "turns": len(turns),
        "skills": tag_skills(answers, db.scalars(select(Skill)), limit=8),
        "facts": {},
    }

    step: KahaniStep | None = None
    source = "question_bank"
    if turns:
        missing_now = [t for t in TOPICS if t not in covered]
        prompt = (PROMPTS / "kahani_next.txt").read_text(encoding="utf-8").format(
            lang=lang, covered=", ".join(covered) or "none", missing=", ".join(missing_now) or "none",
            history="\n".join(f"Q: {t.question or '(unknown)'}\nA: {t.answer}" for t in turns),
        )
        try:
            step = complete_json(providers.llm, db, "kahani_next", prompt, KahaniStep)
            source = "llm"
        except LLMUnavailable:
            step = None

    if step is not None:
        covered = list(dict.fromkeys([*covered, *step.covered_topics]))
        known["facts"] = {k: v for k, v in step.facts.items() if k in SAFE_FACT_KEYS and not SENSITIVE.search(f"{v}")}
    missing = [t for t in TOPICS if t not in covered]
    done = not missing or len(turns) >= MAX_TURNS
    if step is not None and step.done and len(turns) >= MIN_TURNS_BEFORE_DONE:
        done = True

    if done:
        return KahaniNextResponse(transcript=transcript, question=None, topic=None, done=True, known=known,
                                  missing_topics=missing, source=source)
    if step is not None and _valid_question(step.question) and step.topic in missing:
        return KahaniNextResponse(transcript=transcript, question=step.question.strip(), topic=step.topic, done=False,
                                  known=known, missing_topics=missing, source="llm")
    topic = missing[0]
    return KahaniNextResponse(transcript=transcript, question=_bank_question(lang, topic, len(turns)), topic=topic,
                              done=False, known=known, missing_topics=missing, source="question_bank")
