"""Endpoints: GET /careers/recommend, GET /careers, GET /careers/{id}, GET /skills, POST /future-self/ask"""
from fastapi import APIRouter
from sqlalchemy import select

from app.core.deps import DbDep, ProvidersDep, SettingsDep, StudentDep, UserDep
from app.core.errors import not_found
from app.models import Career, Skill
from app.schemas.core import CareerOut, FutureSelfIn, FutureSelfOut, RecommendOut, SkillOut
from app.services import careers

router = APIRouter(tags=["careers"])


@router.get("/careers/recommend", response_model=RecommendOut)
def recommend(user: StudentDep, db: DbDep, providers: ProvidersDep, settings: SettingsDep) -> RecommendOut:
    result = careers.recommend(db, providers, user.id, user.lang, settings.data_dir)
    db.commit()  # persists any newly computed embeddings
    return result


@router.get("/careers", response_model=list[CareerOut])
def list_careers(user: UserDep, db: DbDep) -> list[CareerOut]:
    return [CareerOut.model_validate(c) for c in db.scalars(select(Career).order_by(Career.title_en))]


@router.get("/careers/{career_id}", response_model=CareerOut)
def get_career(career_id: str, user: UserDep, db: DbDep) -> CareerOut:
    career = db.get(Career, career_id)
    if career is None:
        raise not_found("Career")
    return CareerOut.model_validate(career)


@router.get("/skills", response_model=list[SkillOut])
def list_skills(user: UserDep, db: DbDep) -> list[SkillOut]:
    """Skill dictionary (used by the partner portal's mission form)."""
    return [SkillOut.model_validate(s) for s in db.scalars(select(Skill).order_by(Skill.name_en))]


@router.post("/future-self/ask", response_model=FutureSelfOut)
def ask(body: FutureSelfIn, user: UserDep, db: DbDep, providers: ProvidersDep) -> FutureSelfOut:
    result = careers.future_self(db, providers, body.career_id, body.question, body.lang)
    db.commit()  # persists the LLM cache entry
    return result
