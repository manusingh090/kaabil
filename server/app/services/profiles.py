"""Kahani: transcripts to a skill profile (LLM with validator, or the offline tagger)."""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Career, Profile, Skill
from app.providers import Providers
from app.services.llm import LLMUnavailable, complete_json
from app.services.pii import strip_pii
from app.services.skill_tagger import tag_skills

PROMPTS = Path(__file__).resolve().parents[1] / "prompts"
MAX_SKILLS = 8
MAX_INTERESTS = 3


class ExtractedSkill(BaseModel):
    skill_id: str
    quote: str
    confidence: float = Field(0.7, ge=0, le=1)


class ProfileExtraction(BaseModel):
    skills: list[ExtractedSkill] = Field(default_factory=list)
    interest_career_ids: list[str] = Field(default_factory=list)


def _norm(text: str) -> str:
    return " ".join((text or "").split()).casefold()


def validate_extraction(ext: ProfileExtraction, transcript: str, skill_ids: set[str], career_ids: set[str]) -> ProfileExtraction:
    """Drop any skill whose quote is not in the transcript (whitespace/case-normalized) or whose id is unknown."""
    haystack = _norm(transcript)
    seen: set[str] = set()
    skills = []
    for s in sorted(ext.skills, key=lambda s: -s.confidence):
        if s.skill_id in skill_ids and s.skill_id not in seen and _norm(s.quote) and _norm(s.quote) in haystack:
            seen.add(s.skill_id)
            skills.append(s)
    interests = [c for c in dict.fromkeys(ext.interest_career_ids) if c in career_ids][:MAX_INTERESTS]
    return ProfileExtraction(skills=skills[:MAX_SKILLS], interest_career_ids=interests)


def get_or_create_profile(db: Session, user_id: uuid.UUID) -> Profile:
    profile = db.get(Profile, user_id)
    if profile is None:
        profile = Profile(user_id=user_id, facts={}, skills=[], interests={}, constraints={}, version=0)
        db.add(profile)
        db.flush()
    return profile


def profile_text(profile: Profile, skill_names: dict[str, str]) -> str:
    parts = [f"{skill_names.get(s['skill_id'], s['skill_id'])}: {s.get('quote', '')}" for s in profile.skills or []]
    if (profile.interests or {}).get("text"):
        parts.append(profile.interests["text"])
    return "\n".join(parts)


def refresh_embedding(db: Session, providers: Providers, profile: Profile) -> None:
    names = {s.id: s.name_en for s in db.scalars(select(Skill))}
    text = profile_text(profile, names)
    profile.embedding = providers.embedder.embed([text])[0] if text.strip() else None


def extract_profile(db: Session, providers: Providers, user_id: uuid.UUID, transcripts: list[str], lang: str) -> Profile:
    transcript = strip_pii("\n".join(t.strip() for t in transcripts if t and t.strip()))
    skills = list(db.scalars(select(Skill)))
    careers = db.execute(select(Career.id, Career.title_en).order_by(Career.id)).all()
    skill_ids = {s.id for s in skills}
    career_ids = {c.id for c in careers}

    prompt = (PROMPTS / "profile.txt").read_text(encoding="utf-8").format(
        skill_list_with_ids="\n".join(f"- {s.id}: {s.name_en} / {s.name_hi}" for s in skills),
        career_list_with_ids="\n".join(f"- {c.id}: {c.title_en}" for c in careers),
        schema=json.dumps(ProfileExtraction.model_json_schema()),
        lang=lang,
        transcript=transcript,
    )
    try:
        extraction = validate_extraction(
            complete_json(providers.llm, db, "profile", prompt, ProfileExtraction), transcript, skill_ids, career_ids
        )
        source = "llm"
    except LLMUnavailable:
        extraction = ProfileExtraction(skills=[ExtractedSkill(**s) for s in tag_skills(transcript, skills, MAX_SKILLS)])
        source = "offline_tagger"

    profile = get_or_create_profile(db, user_id)
    profile.skills = [s.model_dump() for s in extraction.skills]
    interests = dict(profile.interests or {})
    if extraction.interest_career_ids:
        interests["career_ids"] = extraction.interest_career_ids
    profile.interests = interests
    profile.source = source
    profile.version = (profile.version or 0) + 1
    refresh_embedding(db, providers, profile)
    db.flush()
    return profile


def merge_facts(profile: Profile, facts: dict) -> None:
    merged = dict(profile.facts or {})
    for key, value in facts.items():
        if value is None:
            merged.pop(key, None)
        else:
            merged[key] = value
    profile.facts = merged
