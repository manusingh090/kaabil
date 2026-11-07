"""Endpoints: POST /kahani/next, POST /profile/extract, GET/PUT /profile/me

Contract: infra/openapi.yaml (frozen at noon on day 1). Kahani design: docs/ai_voice_plan.md.
"""
import json
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, UploadFile
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import DbDep, ProvidersDep, StudentDep
from app.core.errors import AppError, bad_request, unavailable
from app.models import Profile, Skill
from app.schemas.core import ExtractIn, ProfileOut, ProfileSkillOut, ProfileUpdate
from app.services import kahani, profiles, speech
from app.services.kahani import KahaniNextResponse, KahaniTurn

router = APIRouter(tags=["profile"])
MAX_AUDIO_BYTES = 20 * 1024 * 1024
_TURNS = TypeAdapter(list[KahaniTurn])


@router.post("/kahani/next", response_model=KahaniNextResponse, summary="Next adaptive Kahani question")
def kahani_next(
    user: StudentDep,
    db: DbDep,
    providers: ProvidersDep,
    lang: Annotated[Literal["hi", "en"], Form()],
    history: Annotated[str, Form(description="JSON array of KahaniTurn for the conversation so far. If the last "
                                             "turn has an empty answer, the latest answer fills it.")] = "[]",
    answer_text: Annotated[str | None, Form(description="Latest answer as text, if already transcribed")] = None,
    audio: Annotated[UploadFile | None, File(description="Latest answer as audio. Send this or answer_text.")] = None,
) -> KahaniNextResponse:
    """Takes the student's latest answer (audio or text) and the conversation so far. Returns the next question as
    text (the phone speaks it), what is known so far, and whether the story is complete enough for the Kaabil Card.
    With no answer and an empty history it returns the welcome question. See docs/ai_voice_plan.md."""
    try:
        turns = _TURNS.validate_python(json.loads(history or "[]"))
    except (ValueError, ValidationError) as exc:
        raise bad_request("invalid_history", "history must be a JSON array of {question, answer}") from exc
    transcript = (answer_text or "").strip()
    if audio is not None and not transcript:
        data = audio.file.read(MAX_AUDIO_BYTES + 1)
        if len(data) > MAX_AUDIO_BYTES:
            raise AppError(413, "too_large", "Audio is larger than 20 MB")
        try:
            transcript, _provider = speech.transcribe(providers.asr, data, audio.filename or "answer.m4a", lang)
        except speech.SpeechUnavailable as exc:
            raise unavailable(f"Speech recognition unavailable: {exc}") from exc
    if not transcript and turns:
        raise bad_request("no_answer", "Send audio or answer_text")
    result = kahani.next_step(db, providers, lang, turns, transcript)
    db.commit()  # persists the LLM cache entry
    return result


def profile_out(db: Session, profile: Profile) -> ProfileOut:
    names = {s.id: s.name_en for s in db.scalars(select(Skill))}
    return ProfileOut(
        user_id=profile.user_id, facts=profile.facts or {}, interests=profile.interests or {},
        constraints=profile.constraints or {}, source=profile.source, version=profile.version,
        skills=[ProfileSkillOut(**s, name=names.get(s["skill_id"], s["skill_id"])) for s in profile.skills or []],
    )


@router.post("/profile/extract", response_model=ProfileOut)
def extract(body: ExtractIn, user: StudentDep, db: DbDep, providers: ProvidersDep) -> ProfileOut:
    profile = profiles.extract_profile(db, providers, user.id, body.transcripts, body.lang)
    db.commit()
    return profile_out(db, profile)


@router.get("/profile/me", response_model=ProfileOut)
def get_me(user: StudentDep, db: DbDep) -> ProfileOut:
    profile = profiles.get_or_create_profile(db, user.id)
    db.commit()
    return profile_out(db, profile)


@router.put("/profile/me", response_model=ProfileOut)
def update_me(body: ProfileUpdate, user: StudentDep, db: DbDep, providers: ProvidersDep) -> ProfileOut:
    profile = profiles.get_or_create_profile(db, user.id)
    if body.facts is not None:
        profiles.merge_facts(profile, body.facts)
    if body.constraints is not None:
        profile.constraints = {**(profile.constraints or {}), **body.constraints}
    if body.interests is not None:
        profile.interests = {**(profile.interests or {}), **body.interests}
    if body.skills is not None:
        known = set(db.scalars(select(Skill.id)))
        unknown = [s.skill_id for s in body.skills if s.skill_id not in known]
        if unknown:
            raise bad_request("unknown_skill", f"Unknown skill ids: {unknown}")
        profile.skills = [s.model_dump() for s in body.skills]
        profile.source = "manual"
    if body.skills is not None or body.interests is not None:
        profiles.refresh_embedding(db, providers, profile)
    profile.version = (profile.version or 0) + 1
    db.commit()
    return profile_out(db, profile)
