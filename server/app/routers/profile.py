"""Endpoints: POST /profile/extract, GET /profile/me, PUT /profile/me"""
from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import DbDep, ProvidersDep, StudentDep
from app.core.errors import bad_request
from app.models import Profile, Skill
from app.schemas.core import ExtractIn, ProfileOut, ProfileSkillOut, ProfileUpdate
from app.services import profiles

router = APIRouter(prefix="/profile", tags=["profile"])


def profile_out(db: Session, profile: Profile) -> ProfileOut:
    names = {s.id: s.name_en for s in db.scalars(select(Skill))}
    return ProfileOut(
        user_id=profile.user_id, facts=profile.facts or {}, interests=profile.interests or {},
        constraints=profile.constraints or {}, source=profile.source, version=profile.version,
        skills=[ProfileSkillOut(**s, name=names.get(s["skill_id"], s["skill_id"])) for s in profile.skills or []],
    )


@router.post("/extract", response_model=ProfileOut)
def extract(body: ExtractIn, user: StudentDep, db: DbDep, providers: ProvidersDep) -> ProfileOut:
    profile = profiles.extract_profile(db, providers, user.id, body.transcripts, body.lang)
    db.commit()
    return profile_out(db, profile)


@router.get("/me", response_model=ProfileOut)
def get_me(user: StudentDep, db: DbDep) -> ProfileOut:
    profile = profiles.get_or_create_profile(db, user.id)
    db.commit()
    return profile_out(db, profile)


@router.put("/me", response_model=ProfileOut)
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
