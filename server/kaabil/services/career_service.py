"""Plan my path outside the chat: read the latest plan, open one path, record feedback."""

from __future__ import annotations

from kaabil.core.http import ApiError
from kaabil.dto.career import CareerFeedbackIn, CareerFeedbackOut, CareerPathOut, CareerPlanOut, RouteForMe
from kaabil.integrations.agents.career_rules import check, situation
from kaabil.repositories.career_repository import CareerRepository
from kaabil.repositories.mongo import Db
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.services.auth_service import Principal
from kaabil.services.career_cost_service import CareerCostService, make_career_cost_service
from kaabil.services.map_service import MapService, make_map_service
from kaabil.shared.common import Lang
from kaabil.shared.domain import Studies


class CareerService:
    def __init__(
        self,
        careers: CareerRepository,
        profiles: ProfileRepository,
        costs: CareerCostService | None = None,
        maps: MapService | None = None,
    ) -> None:
        self._careers = careers
        self._profiles = profiles
        self._costs = costs
        self._maps = maps

    async def plan(self, student_id: str) -> CareerPlanOut:
        plan = await self._careers.plan(student_id)
        if plan is None:
            raise ApiError(404, "career_plan_not_found", "Tap Plan my path in the chat first")
        return CareerPlanOut(
            lang=plan.lang,
            summary=plan.summary,
            cards=plan.cards,
            ruled_out=plan.ruled_out,
            excluded=await self._careers.excluded(student_id),
            updated_at=plan.updated_at,
            costs=await self._costs.summaries(student_id, plan.cards) if self._costs else [],
            nearby=await self._maps.nearby(
                Principal(student_id, "student"), [c.career_id for c in plan.cards]
            )
            if self._maps
            else [],
        )

    async def path(self, student_id: str, career_id: str, lang: Lang = "en") -> CareerPathOut:
        entry = await self._careers.get(career_id)
        if entry is None:
            raise ApiError(404, "career_not_found", "No career path with this id")
        profile = await self._profiles.get(student_id)
        facts = profile.facts if profile else []
        studies = Studies.from_facts(facts)
        sit = situation(studies, {f.key: f.value for f in facts if f.confirmed})
        routes = []
        for route in entry.routes:
            c = check(route, sit)
            routes.append(
                RouteForMe(
                    id=route.id,
                    label=route.label,
                    where=route.where,
                    duration=route.duration,
                    cost_min=route.cost.min,
                    cost_max=route.cost.max,
                    cost_note=route.cost.note,
                    steps=route.steps,
                    status=c.status,
                    reasons=c.reasons,
                    watch_outs=c.watch,
                )
            )
        return CareerPathOut(
            career_id=entry.id,
            title=entry.title.get(lang),
            sector=entry.sector,
            stem=entry.stem,
            work_type=list(entry.work_type),
            summary=entry.summary,
            routes=routes,
            learn=entry.learn,
            official_modules=entry.official.modules if entry.official else [],
            official_source=str(entry.official.source_url) if entry.official else None,
            ladder=entry.ladder,
            pay=entry.pay,
            earn_after=entry.earn_after,
            skills_now=entry.skills_now,
            free_learning=entry.free_learning,
            sources=entry.sources,
            state_link=entry.state_links.get(studies.state or ""),
        )

    async def feedback(self, student_id: str, body: CareerFeedbackIn) -> CareerFeedbackOut:
        if await self._careers.get(body.career_id) is None:
            raise ApiError(404, "career_not_found", "No career path with this id")
        saved = await self._careers.add_feedback(student_id, body.career_id, body.verdict, body.reason)
        return CareerFeedbackOut(
            career_id=saved.career_id,
            verdict=saved.verdict,
            excluded=await self._careers.excluded(student_id),
        )


def make_career_service(db: Db) -> CareerService:
    return CareerService(
        CareerRepository(db), ProfileRepository(db), make_career_cost_service(db), make_map_service(db)
    )
