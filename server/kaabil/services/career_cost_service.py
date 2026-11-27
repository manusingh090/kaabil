"""Cost, payback and salary for a career path, with the student's own scholarships (docs/PLAN_NEXT.md 4.8).

Reads the money data, the career catalogue (route names), the scheme catalogue (amounts) and the
student's latest Find money check; the numbers are worked out by `cost_math`, never by an LLM.
"""

from __future__ import annotations

from kaabil.core.http import ApiError
from kaabil.dto.career_money import CareerCostOut, CostSummary, RouteCostOut
from kaabil.repositories.career_money_repository import CareerMoneyRepository
from kaabil.repositories.career_repository import CareerRepository
from kaabil.repositories.mongo import Db
from kaabil.repositories.scheme_repository import SchemeRepository
from kaabil.services.cost_math import route_cost
from kaabil.shared.common import Lang
from kaabil.shared.domain import CareerCard, SchemeResult
from kaabil.shared.schemes import SchemeEntry

NO_DATA = "No checked cost data for this path yet."


class CareerCostService:
    def __init__(
        self, careers: CareerRepository, money: CareerMoneyRepository, schemes: SchemeRepository
    ) -> None:
        self._careers = careers
        self._money = money
        self._schemes = schemes

    async def _inputs(self, student_id: str) -> tuple[list[SchemeResult], dict[str, SchemeEntry]]:
        check = await self._schemes.latest(student_id)
        if check is None:
            return [], {}
        return check.results, {s.id: s for s in await self._schemes.catalogue()}

    async def cost(
        self, student_id: str, career_id: str, route_id: str | None = None, lang: Lang = "en"
    ) -> CareerCostOut:
        entry = await self._careers.get(career_id)
        if entry is None:
            raise ApiError(404, "career_not_found", "No career path with this id")
        if route_id is not None and entry.route(route_id) is None:
            raise ApiError(404, "route_not_found", "This path has no route with this id")
        title = entry.title.get(lang)
        money = await self._money.get(career_id)
        meta = await self._money.assumptions()
        wanted = [route_id] if route_id else [r.id for r in entry.routes]
        if money is None or meta is None or not any(money.route(r) for r in wanted):
            return CareerCostOut(
                career_id=career_id, title=title, available=False, message=NO_DATA, routes=[]
            )
        check = await self._schemes.latest(student_id)
        results = check.results if check else []
        schemes = {s.id: s for s in await self._schemes.catalogue()} if check else {}
        labels = {r.id: r.label for r in entry.routes}
        routes = []
        for route in money.routes:
            if route.route_id in wanted:
                cost = route_cost(route, meta.assumptions, money.salary, results, schemes, meta.schemes)
                routes.append(RouteCostOut(label=labels[route.route_id], **cost.model_dump()))
        a = meta.assumptions
        return CareerCostOut(
            career_id=career_id,
            title=title,
            available=True,
            routes=routes,
            salary=money.salary,
            eligibility_checked_at=check.updated_at if check else None,
            assumptions=[
                a.study_days_per_month.source,
                a.bus_fare_per_stage.source,
                a.district_km_one_way.source,
                a.hostel_per_month.source,
            ],
        )

    async def summaries(self, student_id: str, cards: list[CareerCard]) -> list[CostSummary]:
        """Net cost and payback for the route on each plan card that has cost data."""
        money = await self._money.many([c.career_id for c in cards])
        meta = await self._money.assumptions()
        if not money or meta is None:
            return []
        results, schemes = await self._inputs(student_id)
        out = []
        for card in cards:
            data = money.get(card.career_id)
            route = data.route(card.route.id) if data else None
            if data is None or route is None:
                continue
            c = route_cost(route, meta.assumptions, data.salary, results, schemes, meta.schemes)
            out.append(
                CostSummary(
                    career_id=card.career_id,
                    route_id=route.route_id,
                    net_low=c.net_low,
                    net_high=c.net_high,
                    payback_month=c.payback_typical_pay.month if c.payback_typical_pay else None,
                    payback_month_low_pay=c.payback_low_pay.month if c.payback_low_pay else None,
                    has_salary=data.salary is not None,
                )
            )
        return out


def make_career_cost_service(db: Db) -> CareerCostService:
    return CareerCostService(CareerRepository(db), CareerMoneyRepository(db), SchemeRepository(db))
