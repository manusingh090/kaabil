from typing import Annotated

from fastapi import APIRouter, Path, status

from kaabil.controllers.deps import Profiles, Student
from kaabil.core.http import AUTH, ERRORS, not_built, roles
from kaabil.dto.profile import FactsConfirm, ProfileOut, ProfileUpdate, PublicCardOut
from kaabil.shared.domain import Studies

router = APIRouter(tags=["profile"], responses=ERRORS)


@router.get("/profile/me", response_model=ProfileOut, openapi_extra=roles("student"))
async def get_profile(me: Student, profiles: Profiles) -> ProfileOut:
    return await profiles.get(me.id)


@router.patch("/profile/me", response_model=ProfileOut, openapi_extra=roles("student"))
async def edit_profile(body: ProfileUpdate, me: Student, profiles: Profiles) -> ProfileOut:
    """Edit the five profile fields. The card is rebuilt (same share code) and waits for the teacher again."""
    return await profiles.edit(me.id, body)


@router.delete("/profile/me", status_code=status.HTTP_204_NO_CONTENT, openapi_extra=roles("student"))
async def delete_profile(me: Student, profiles: Profiles) -> None:
    """Delete the profile, the Kaabil Card (its link stops working) and the conversations behind them."""
    await profiles.delete(me.id)


@router.put("/profile/me/studies", response_model=ProfileOut, openapi_extra=roles("student"))
async def edit_studies(body: Studies, me: Student, profiles: Profiles) -> ProfileOut:
    """Replace class or course and place (asked first in Know me). Send every value; null clears it.
    They show on the Kaabil Card, so the card waits for the teacher again."""
    return await profiles.edit_studies(me.id, body)


@router.post(
    "/profile/me/facts", response_model=ProfileOut, dependencies=AUTH, openapi_extra=roles("student")
)
def confirm_facts(body: FactsConfirm) -> ProfileOut:
    """The student agreed at read-back; these facts become confirmed and rules may use them."""
    not_built()


@router.get("/cards/{share_code}", response_model=PublicCardOut, openapi_extra=roles("public"))
async def public_card(
    share_code: Annotated[str, Path(pattern=r"^[A-Z0-9]{8}$")], profiles: Profiles
) -> PublicCardOut:
    """A shared Kaabil Card. Visible as soon as it is made; `card.verified` shows the teacher's check."""
    return await profiles.public_card(share_code)
