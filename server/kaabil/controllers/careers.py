from typing import Annotated

from fastapi import APIRouter, Path, Query

from kaabil.controllers.deps import Careers, Student
from kaabil.core.http import ERRORS, roles
from kaabil.dto.career import CareerFeedbackIn, CareerFeedbackOut, CareerPathOut, CareerPlanOut
from kaabil.shared.common import Lang

router = APIRouter(tags=["careers"], responses=ERRORS)


@router.get("/careers/me", response_model=CareerPlanOut, openapi_extra=roles("student"))
async def my_plan(me: Student, careers: Careers) -> CareerPlanOut:
    """The latest Plan my path result: path cards, what the rules ruled out and why, rejected paths.

    Plans are made in the chat: `POST /chat/turn` with `button=career`."""
    return await careers.plan(me.id)


@router.get("/careers/{career_id}", response_model=CareerPathOut, openapi_extra=roles("student"))
async def career_path(
    career_id: Annotated[str, Path(pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$", max_length=64)],
    me: Student,
    careers: Careers,
    lang: Annotated[Lang, Query(description="Language of the title")] = "en",
) -> CareerPathOut:
    """One path in full: every route with this student's status, what you study, what you can become,
    pay (official or estimate) and sources. All from the checked catalogue."""
    return await careers.path(me.id, career_id, lang)


@router.post("/careers/me/feedback", response_model=CareerFeedbackOut, openapi_extra=roles("student"))
async def feedback(body: CareerFeedbackIn, me: Student, careers: Careers) -> CareerFeedbackOut:
    """Record "this doesn't fit" (left out of the next plan) or "I'm interested". The latest verdict wins."""
    return await careers.feedback(me.id, body)
