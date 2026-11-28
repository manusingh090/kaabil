from typing import Annotated

from fastapi import APIRouter, Path
from fastapi.responses import JSONResponse

from kaabil.controllers.deps import Money, ReaderLang, Student, Texts, in_reader_lang
from kaabil.core.http import ERRORS, roles
from kaabil.dto.money import EligibilityOut, SchemeSummaryOut
from kaabil.shared.schemes import SchemeEntry

router = APIRouter(tags=["find money"], responses=ERRORS)


@router.get("/eligibility/me", response_model=EligibilityOut, openapi_extra=roles("student"))
async def my_check(me: Student, money: Money, texts: Texts, lang: ReaderLang = None) -> JSONResponse:
    """The latest Find money result: every scheme as eligible / not eligible / not sure, each
    criterion with the AI's and the rule's verdict and the cited clause, documents, deadline.

    Checks are made in the chat: `POST /chat/turn` with `button=eligibility`."""
    return await in_reader_lang(texts, await money.latest(me.id), me.id, lang)


@router.get("/schemes", response_model=list[SchemeSummaryOut], openapi_extra=roles("public"))
async def schemes(money: Money, texts: Texts, lang: ReaderLang = None) -> JSONResponse:
    """Every scheme Kaabil can check, with what it pays, its deadline and the official apply link."""
    return await in_reader_lang(texts, await money.schemes(), None, lang)


@router.get("/schemes/{scheme_id}", response_model=SchemeEntry, openapi_extra=roles("public"))
async def scheme(
    scheme_id: Annotated[str, Path(pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$", max_length=64)],
    money: Money,
    texts: Texts,
    lang: ReaderLang = None,
) -> JSONResponse:
    """One scheme in full: official clauses word for word, criteria and their hard rules, documents."""
    return await in_reader_lang(texts, await money.scheme(scheme_id), None, lang)
