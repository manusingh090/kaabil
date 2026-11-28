"""Mentor modules: a mentor writes short courses and sells them; students browse, buy and read them.

Guardrails:
- payment is simulated: a purchase records the split (mentor and Kaabil), nothing is charged
- a price is capped (`MAX_MODULE_PRICE`) and the split is worked out in code, never by an LLM
- buying twice never charges twice; a student never sees a locked lesson's text
- only the mentor who wrote a module can change it; switching it off keeps it for students who bought it
"""

from __future__ import annotations

import logging
from typing import Any

from kaabil.core.http import ApiError
from kaabil.dto.mentors import MentorBrief, OrganisationOut
from kaabil.dto.modules import (
    LessonOut,
    MentorModuleOut,
    MentorModulesOut,
    ModuleIn,
    ModuleOut,
    ModulePatch,
    PurchaseOut,
    SaleOut,
)
from kaabil.models import MentorModule, ModulePurchase
from kaabil.repositories.career_repository import CareerRepository
from kaabil.repositories.mentor_repository import MentorRepository
from kaabil.repositories.module_repository import ModuleRepository
from kaabil.repositories.mongo import Db, new_id
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.notification_service import NotificationService, make_notification_service
from kaabil.shared.common import Lang
from kaabil.shared.modules import KAABIL_SHARE_PERCENT, split

log = logging.getLogger(__name__)


def not_found() -> ApiError:
    return ApiError(404, "module_not_found", "No such module")


class ModuleService:
    def __init__(
        self,
        modules: ModuleRepository,
        mentors: MentorRepository,
        users: UserRepository,
        careers: CareerRepository,
        notifications: NotificationService | None = None,
    ) -> None:
        self._modules = modules
        self._mentors = mentors
        self._users = users
        self._careers = careers
        self._notifications = notifications

    # ------------------------------------------------------------ shapes

    async def _brief(self, mentor_id: str) -> MentorBrief | None:
        user = await self._users.get(mentor_id)
        mentor = await self._mentors.mentor(mentor_id)
        if user is None:
            return None
        org = await self._mentors.organisation(mentor.organisation_id) if mentor else None
        return MentorBrief(
            id=mentor_id,
            name=user.name or "Mentor",
            phone=user.phone,
            title=mentor.title if mentor else "Mentor",
            organisation=OrganisationOut(id=org.id, name=org.name, kind=org.kind, verified=org.verified)
            if org
            else None,
        )

    async def _out(
        self, m: MentorModule, *, owned: bool, lang: Lang, plan: list[str] | None = None
    ) -> ModuleOut:
        titles = await self._careers.titles(m.career_ids, lang)
        return ModuleOut(
            id=m.id,
            title=m.title,
            about=m.about,
            career_ids=m.career_ids,
            career_titles=[titles.get(c, c) for c in m.career_ids],
            lang=m.lang,
            price=m.price,
            mentor=await self._brief(m.mentor_id),
            lesson_count=len(m.lessons),
            lessons=[
                LessonOut(
                    title=lesson.title,
                    body=lesson.body if owned else None,
                    link=str(lesson.link) if owned and lesson.link else None,
                )
                for lesson in m.lessons
            ],
            owned=owned,
            active=m.active,
            fits_your_plan=bool(plan and set(plan) & set(m.career_ids)),
        )

    async def _plan(self, student_id: str) -> list[str]:
        plan = await self._careers.plan(student_id)
        return [c.career_id for c in plan.cards] if plan else []

    # ------------------------------------------------------------ mentor

    async def _mentor_out(self, m: MentorModule, sales: list[ModulePurchase], lang: Lang) -> MentorModuleOut:
        mine = [s for s in sales if s.module_id == m.id]
        base = await self._out(m, owned=True, lang=lang)
        return MentorModuleOut(
            **base.model_dump(), sales=len(mine), earned=sum(s.mentor_rupees for s in mine)
        )

    async def mine(self, mentor_id: str, lang: Lang = "en") -> MentorModulesOut:
        modules = await self._modules.of_mentor(mentor_id)
        sales = await self._modules.sales_of(mentor_id)
        titles = {m.id: m.title for m in modules}
        buyers = {u.id: u for u in await self._users.many(sorted({s.student_id for s in sales}))}
        return MentorModulesOut(
            modules=[await self._mentor_out(m, sales, lang) for m in modules],
            sales=[
                SaleOut(
                    module_id=s.module_id,
                    module_title=titles.get(s.module_id, ""),
                    student_name=(buyers[s.student_id].name if s.student_id in buyers else "") or "A student",
                    price=s.price,
                    mentor_rupees=s.mentor_rupees,
                    status=s.status,
                    created_at=s.created_at,
                )
                for s in sales
            ],
            earned=sum(s.mentor_rupees for s in sales),
            kaabil_share_percent=KAABIL_SHARE_PERCENT,
        )

    async def create(self, mentor_id: str, body: ModuleIn, lang: Lang = "en") -> MentorModuleOut:
        if await self._mentors.mentor(mentor_id) is None:
            raise ApiError(403, "not_a_mentor", "Only a mentor with a mentor profile can sell modules")
        title = body.title.strip()
        if len(title) < 3:
            raise ApiError(422, "invalid_module", "Give the module a title")
        module = await self._modules.insert(
            MentorModule.model_validate(
                {"_id": new_id(), "mentor_id": mentor_id, **body.model_dump(mode="python"), "title": title}
            )
        )
        return await self._mentor_out(module, [], lang)

    async def update(
        self, mentor_id: str, module_id: str, body: ModulePatch, lang: Lang = "en"
    ) -> MentorModuleOut:
        changes: dict[str, Any] = body.model_dump(mode="json", exclude_unset=True, exclude_none=True)
        if "title" in changes:
            changes["title"] = changes["title"].strip()
        module = await self._modules.update(module_id, mentor_id, changes) if changes else None
        if module is None:
            module = await self._modules.get(module_id)
            if module is None or module.mentor_id != mentor_id:
                raise not_found()
        return await self._mentor_out(module, await self._modules.sales_of(mentor_id), lang)

    # ------------------------------------------------------------ student

    async def browse(self, student_id: str, career: str | None = None, lang: Lang = "en") -> list[ModuleOut]:
        """Modules on sale, the ones for paths in the student's plan first, then their mentors' modules.
        Modules the student already has are listed too (marked `owned`)."""
        plan = await self._plan(student_id)
        mentors = await self._mentors.mentors_of(student_id)
        on_sale = await self._modules.active([career] if career else None)
        owned_ids = {p.module_id for p in await self._modules.bought_by(student_id)}
        extra = await self._modules.by_ids([i for i in owned_ids if i not in {m.id for m in on_sale}])
        found = [*on_sale, *extra.values()]

        def rank(m: MentorModule) -> tuple[int, int, int]:
            return (
                0 if set(plan) & set(m.career_ids) else 1,
                0 if m.mentor_id in mentors else 1,
                0 if m.price == 0 else 1,
            )

        found.sort(key=rank)
        return [
            await self._out(m, owned=m.id in owned_ids or m.price == 0, lang=lang, plan=plan) for m in found
        ]

    async def one(self, student_id: str, module_id: str, lang: Lang = "en") -> ModuleOut:
        module = await self._modules.get(module_id)
        if module is None:
            raise not_found()
        owned = module.price == 0 or await self._modules.purchase(module_id, student_id) is not None
        if not module.active and not owned:
            raise not_found()
        return await self._out(module, owned=owned, lang=lang, plan=await self._plan(student_id))

    async def buy(self, student_id: str, module_id: str, lang: Lang = "en") -> PurchaseOut:
        """Simulated payment: the split is recorded once, nothing is charged. Safe to repeat."""
        module = await self._modules.get(module_id)
        if module is None:
            raise not_found()
        existing = await self._modules.purchase(module_id, student_id)
        if existing is None and not module.active:
            raise ApiError(409, "module_closed", "This module is not on sale any more")
        if module.mentor_id == student_id:
            raise ApiError(409, "own_module", "This is your own module")
        mentor_rupees, kaabil_rupees = split(module.price)
        purchase, created = await self._modules.buy(
            ModulePurchase.model_validate(
                {
                    "_id": new_id(),
                    "module_id": module.id,
                    "student_id": student_id,
                    "mentor_id": module.mentor_id,
                    "price": module.price,
                    "mentor_rupees": mentor_rupees,
                    "kaabil_rupees": kaabil_rupees,
                }
            )
        )
        if created:
            await self._tell_mentor(module, purchase, student_id)
        note = (
            "It is free: the lessons are open."
            if purchase.price == 0
            else f"Payment of ₹{purchase.price} recorded (demo: no money was taken). The lessons are open."
        )
        if not created:
            note = "You already have this module."
        return PurchaseOut(
            module=await self._out(module, owned=True, lang=lang, plan=await self._plan(student_id)),
            price=purchase.price,
            status=purchase.status,
            note=note,
        )

    async def _tell_mentor(self, module: MentorModule, purchase: ModulePurchase, student_id: str) -> None:
        if self._notifications is None:
            return
        student = await self._users.get(student_id)
        try:
            await self._notifications.notify(
                key=f"module_sale:{purchase.id}",
                kind="module_sale",
                channel="in_app",
                text_key="module.sold",
                values={
                    "name": (student.name if student else "") or "A student",
                    "module": module.title,
                    "module_id": module.id,
                    "pay": purchase.mentor_rupees,
                },
                user_id=module.mentor_id,
            )
        except Exception as ex:  # an alert must never undo a purchase
            log.warning("Module sale alert not stored: %s", type(ex).__name__)


def make_module_service(db: Db) -> ModuleService:
    return ModuleService(
        ModuleRepository(db),
        MentorRepository(db),
        UserRepository(db),
        CareerRepository(db),
        make_notification_service(db),
    )
