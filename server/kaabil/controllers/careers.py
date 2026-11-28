from typing import Annotated

from fastapi import APIRouter, Path, Query
from fastapi.responses import JSONResponse

from kaabil.controllers.deps import CareerCosts, Careers, ReaderLang, Student, Texts, in_reader_lang
from kaabil.core.http import ERRORS, roles
from kaabil.dto.career import CareerFeedbackIn, CareerFeedbackOut, CareerPathOut, CareerPlanOut
from kaabil.dto.career_money import CareerCostOut
from kaabil.shared.common import Lang

router = APIRouter(tags=["careers"], responses=ERRORS)

CareerId = Annotated[str, Path(pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$", max_length=64)]


@router.get("/careers/me", response_model=CareerPlanOut, openapi_extra=roles("student"))
async def my_plan(me: Student, careers: Careers, texts: Texts, lang: ReaderLang = None) -> JSONResponse:
    """The latest Plan my path result: path cards, what the rules ruled out and why, rejected paths.

    Plans are made in the chat: `POST /chat/turn` with `button=career`."""
    return await in_reader_lang(texts, await careers.plan(me.id), me.id, lang)


@router.get("/careers/{career_id}", response_model=CareerPathOut, openapi_extra=roles("student"))
async def career_path(
    career_id: Annotated[str, Path(pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$", max_length=64)],
    me: Student,
    careers: Careers,
    texts: Texts,
    lang: Annotated[Lang, Query(description="Language to show the path in")] = "en",
) -> JSONResponse:
    """One path in full: every route with this student's status, what you study, what you can become,
    pay (official or estimate) and sources. All from the checked catalogue."""
    return await in_reader_lang(texts, await careers.path(me.id, career_id, lang), me.id, lang)


@router.get("/careers/{career_id}/cost", response_model=CareerCostOut, openapi_extra=roles("student"))
async def career_cost(
    career_id: CareerId,
    me: Student,
    costs: CareerCosts,
    texts: Texts,
    route_id: Annotated[
        str | None,
        Query(
            pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$", max_length=64, description="One route; all when left out"
        ),
    ] = None,
    lang: Annotated[Lang, Query(description="Language to show the costs in")] = "en",
) -> JSONResponse:
    """Cost, scholarships, stipend, net cost, salary and payback month for each route of a path.

    Scholarships come from this student's latest Find money check: eligible schemes for the route's
    course level are subtracted at their lowest amount; "not sure" ones are listed apart. Every figure
    has its source and says official or estimate. A path with no cost data yet answers
    `available: false` (not an error)."""
    return await in_reader_lang(texts, await costs.cost(me.id, career_id, route_id, lang), me.id, lang)


@router.post("/careers/me/feedback", response_model=CareerFeedbackOut, openapi_extra=roles("student"))
async def feedback(body: CareerFeedbackIn, me: Student, careers: Careers) -> CareerFeedbackOut:
    """Record "this doesn't fit" (left out of the next plan) or "I'm interested". The latest verdict wins."""
    return await careers.feedback(me.id, body)
