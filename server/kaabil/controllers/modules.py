from typing import Annotated

from fastapi import APIRouter, Path, Query

from kaabil.controllers.deps import MentorRole, Modules, Student
from kaabil.core.http import ERRORS, roles
from kaabil.dto.modules import (
    MentorModuleOut,
    MentorModulesOut,
    ModuleIn,
    ModuleOut,
    ModulePatch,
    PurchaseOut,
)
from kaabil.shared.common import Lang

router = APIRouter(tags=["mentor modules"], responses=ERRORS)

Id = Annotated[str, Path(pattern=r"^[0-9a-f]{24}$")]
TextLang = Annotated[Lang, Query(description="Language for career titles")]


# ---------------------------------------------------------------- mentor


@router.get("/mentor/modules", response_model=MentorModulesOut, openapi_extra=roles("mentor"))
async def my_modules(me: MentorRole, modules: Modules, lang: TextLang = "en") -> MentorModulesOut:
    """The mentor's modules with their sales, and what the mentor earned (simulated payments)."""
    return await modules.mine(me.id, lang)


@router.post(
    "/mentor/modules", response_model=MentorModuleOut, status_code=201, openapi_extra=roles("mentor")
)
async def create_module(
    body: ModuleIn, me: MentorRole, modules: Modules, lang: TextLang = "en"
) -> MentorModuleOut:
    """Put a module on sale: title, the paths it helps with, a price in rupees (0 = free) and 1 to 20
    lessons. 403 for a mentor account without a mentor profile."""
    return await modules.create(me.id, body, lang)


@router.patch("/mentor/modules/{module_id}", response_model=MentorModuleOut, openapi_extra=roles("mentor"))
async def update_module(
    module_id: Id, body: ModulePatch, me: MentorRole, modules: Modules, lang: TextLang = "en"
) -> MentorModuleOut:
    """Change a module, or take it off sale with `active: false` (buyers keep it). Own modules only."""
    return await modules.update(me.id, module_id, body, lang)


# ---------------------------------------------------------------- student


@router.get("/modules", response_model=list[ModuleOut], openapi_extra=roles("student"))
async def browse_modules(
    me: Student,
    modules: Modules,
    career: Annotated[str | None, Query(max_length=64, description="Only modules for this path")] = None,
    lang: TextLang = "en",
) -> list[ModuleOut]:
    """Modules on sale, those for paths in the student's plan first, then their mentors' modules. Lesson
    texts only for modules the student has (bought, or free)."""
    return await modules.browse(me.id, career, lang)


@router.get("/modules/{module_id}", response_model=ModuleOut, openapi_extra=roles("student"))
async def one_module(module_id: Id, me: Student, modules: Modules, lang: TextLang = "en") -> ModuleOut:
    return await modules.one(me.id, module_id, lang)


@router.post("/modules/{module_id}/buy", response_model=PurchaseOut, openapi_extra=roles("student"))
async def buy_module(module_id: Id, me: Student, modules: Modules, lang: TextLang = "en") -> PurchaseOut:
    """Buy (or, when free, open) a module. Demo build: the payment is simulated and the split recorded
    (80% mentor, 20% Kaabil); nothing is charged. Safe to repeat: a second tap never records a second sale."""
    return await modules.buy(me.id, module_id, lang)
