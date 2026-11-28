from typing import Annotated

from fastapi import APIRouter, Path, Query, status
from fastapi.responses import JSONResponse

from kaabil.controllers.deps import Profiles, Student, Texts, in_reader_lang
from kaabil.core.http import ERRORS, roles
from kaabil.dto.profile import FactsConfirm, ProfileOut, ProfileUpdate, PublicCardOut
from kaabil.shared.common import Lang
from kaabil.shared.domain import Studies

CardLang = Annotated[
    Lang, Query(description="Language for the Kaabil Card's words (hi or mr are translated once, then saved)")
]

router = APIRouter(tags=["profile"], responses=ERRORS)


@router.get("/profile/me", response_model=ProfileOut, openapi_extra=roles("student"))
async def get_profile(me: Student, profiles: Profiles, texts: Texts, lang: CardLang = "en") -> JSONResponse:
    """The saved profile. The five fields and studies stay in English (they are edited and read by the
    agents); the card, Proofs of Skill and vouches are in `lang`."""
    out = await profiles.get(me.id, lang)
    return await in_reader_lang(
        texts, out, me.id, lang, keep=frozenset({"fields", "facts", "studies", "card"})
    )


@router.patch("/profile/me", response_model=ProfileOut, openapi_extra=roles("student"))
async def edit_profile(
    body: ProfileUpdate, me: Student, profiles: Profiles, lang: CardLang = "en"
) -> ProfileOut:
    """Edit the five profile fields. The card is rebuilt (same share code) and waits for the teacher again."""
    return await profiles.edit(me.id, body, lang)


@router.delete("/profile/me", status_code=status.HTTP_204_NO_CONTENT, openapi_extra=roles("student"))
async def delete_profile(me: Student, profiles: Profiles) -> None:
    """Delete the profile, the Kaabil Card (its link stops working) and the conversations behind them."""
    await profiles.delete(me.id)


@router.put("/profile/me/studies", response_model=ProfileOut, openapi_extra=roles("student"))
async def edit_studies(body: Studies, me: Student, profiles: Profiles, lang: CardLang = "en") -> ProfileOut:
    """Replace class or course and place (asked first in Know me). Send every value; null clears it.
    They show on the Kaabil Card, so the card waits for the teacher again."""
    return await profiles.edit_studies(me.id, body, lang)


@router.post("/profile/me/facts", response_model=ProfileOut, openapi_extra=roles("student"))
async def confirm_facts(
    body: FactsConfirm, me: Student, profiles: Profiles, lang: CardLang = "en"
) -> ProfileOut:
    """The student agreed at read-back; these facts become confirmed and rules may use them.

    For now Plan my path's facts: `school_stream`, `age` and `can_relocate`. Study facts go through
    `PUT /profile/me/studies`. Not on the Kaabil Card, so the teacher's check is kept."""
    return await profiles.confirm_facts(me.id, body, lang)


@router.get("/cards/{share_code}", response_model=PublicCardOut, openapi_extra=roles("public"))
async def public_card(
    share_code: Annotated[str, Path(pattern=r"^[A-Z0-9]{8}$")], profiles: Profiles, lang: CardLang = "en"
) -> PublicCardOut:
    """A shared Kaabil Card, in English unless `lang` asks for Hindi or Marathi.
    Visible as soon as it is made."""
    return await profiles.public_card(share_code, lang)
