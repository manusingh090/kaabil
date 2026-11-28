"""`GET /careers/{career_id}/cost` and the cost summary on plan cards, over HTTP and MongoDB."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from kaabil.core.config import Settings
from kaabil.integrations.embeddings import FakeEmbedder
from kaabil.main import create_app
from kaabil.models import CareerPlan, EligibilityCheck
from kaabil.repositories.career_money_repository import CareerMoneyRepository
from kaabil.repositories.career_repository import CareerRepository
from kaabil.repositories.mongo import connect, ensure_indexes, new_id
from kaabil.repositories.scheme_repository import SchemeRepository
from kaabil.services.catalogue_service import seed_careers, seed_schemes
from kaabil.shared.career_money import CareerMoney, MoneySource, RouteMoney
from kaabil.shared.domain import CareerCard, CareerRouteCard
from scripts.seed_career_money import read_money
from scripts.seed_careers import read_catalogue
from scripts.seed_schemes import read_schemes
from tests.conftest import MONGO_URL
from tests.test_chat_api import bearer, login
from tests.test_cost_math import result

SRC = MoneySource.model_validate(
    {"name": "test", "url": "https://example.gov.in/a", "checked": "2026-11-27", "basis": "estimate"}
)
# A technical degree route, so the student's scholarships show up (the drafted data has none yet).
BTECH = CareerMoney(
    career_id="software_developer",
    routes=[
        RouteMoney.model_validate(
            {
                "route_id": "btech",
                "months": 48,
                "months_source": SRC,
                "where": "home",
                "course_level": "ug",
                "technical": True,
                "fees": {"low": 100000, "high": 120000, "per": "year", "source": SRC},
            }
        )
    ],
)


async def _seed(settings: Settings) -> None:
    client = connect(settings.mongo_url)
    try:
        db = client[settings.mongo_db]
        await ensure_indexes(db)
        await seed_careers(CareerRepository(db), read_catalogue(), FakeEmbedder())
        await seed_schemes(SchemeRepository(db), read_schemes(), FakeEmbedder())
        money = read_money()
        money.careers.append(BTECH)
        await CareerMoneyRepository(db).replace_catalogue(money)
    finally:
        await client.close()


async def _save(settings: Settings, doc: EligibilityCheck | CareerPlan) -> None:
    client = connect(settings.mongo_url)
    try:
        db = client[settings.mongo_db]
        if isinstance(doc, EligibilityCheck):
            await SchemeRepository(db).save_check(doc)
        else:
            await CareerRepository(db).save_plan(doc)
    finally:
        await client.close()


@pytest.fixture
def settings(mongo_db_name: str) -> Settings:
    return Settings(env="test", mongo_url=MONGO_URL, mongo_db=mongo_db_name)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    asyncio.run(_seed(settings))
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def student(client: TestClient) -> tuple[str, str]:
    body = login(client)
    return body["access_token"], body["user"]["id"]


def check(student_id: str, *results: Any) -> EligibilityCheck:
    return EligibilityCheck(
        id=new_id(),
        student_id=student_id,
        thread_id=new_id(),
        message_id="msg-00000001",
        lang="en",
        results=list(results),
        summary="test",
        catalogue_version=1,
    )


def test_cost_of_a_path_with_sources(client: TestClient) -> None:
    token, _ = student(client)
    r = client.get("/careers/chartered_accountant/cost", headers=bearer(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["available"] and body["eligibility_checked_at"] is None
    [ca] = body["routes"]
    assert ca["route_id"] == "ca_foundation" and ca["label"]
    parts = ("fees", "exams", "materials", "living")
    assert ca["cost_low"] == sum(ca[p]["low"] for p in parts)
    assert ca["net_high"] == max(0, ca["cost_high"] - ca["scholarships"] - ca["stipend"]["low"])
    assert ca["fees"]["sources"][0]["basis"] in ("official", "estimate")
    assert ca["payback_typical_pay"]["month"] is not None
    assert body["salary"]["start"]["sources"] and body["assumptions"]


def test_scholarships_from_the_students_own_check(client: TestClient, settings: Settings) -> None:
    token, sid = student(client)
    saved = check(sid, result("aicte_pragati_degree"), result("pm_usp_csss", "not_sure"))
    asyncio.run(_save(settings, saved))
    body = client.get("/careers/software_developer/cost?route_id=btech", headers=bearer(token)).json()
    assert body["eligibility_checked_at"] is not None
    [btech] = body["routes"]
    shares = {s["scheme_id"]: s for s in btech["schemes"]}
    assert shares["aicte_pragati_degree"]["rupees"] == 50000 * 3, "lowest amount, at most 3 years"
    assert shares["pm_usp_csss"]["status"] == "need_checking" and shares["pm_usp_csss"]["rupees"] == 0
    assert btech["scholarships"] == 150000
    assert (btech["cost_low"], btech["net_low"]) == (400000, 250000)
    assert btech["missing"] == ["exams", "materials", "salary"] and btech["payback_typical_pay"] is None


def test_no_cost_data_yet_is_not_an_error(client: TestClient) -> None:
    token, _ = student(client)
    body = client.get("/careers/ai_engineer/cost", headers=bearer(token)).json()
    assert body["available"] is False and body["routes"] == [] and body["message"]


def test_unknown_career_or_route_is_404(client: TestClient) -> None:
    token, _ = student(client)
    assert client.get("/careers/no_such_path/cost", headers=bearer(token)).status_code == 404
    missing_route = client.get("/careers/bank_po/cost?route_id=no_such_route", headers=bearer(token))
    assert missing_route.status_code == 404 and missing_route.json()["error"]["code"] == "route_not_found"


def test_cost_is_for_students_only(client: TestClient) -> None:
    assert client.get("/careers/bank_po/cost").status_code == 401


def test_plan_cards_carry_a_cost_summary(client: TestClient, settings: Settings) -> None:
    token, sid = student(client)
    entries = {c.id: c for c in read_catalogue().careers}

    def card(career_id: str, route_id: str) -> CareerCard:
        entry, route = entries[career_id], entries[career_id].route(route_id)
        assert route is not None
        return CareerCard(
            career_id=career_id,
            title=entry.title.en,
            sector=entry.sector,
            stem=entry.stem,
            work_type=list(entry.work_type),
            summary=entry.summary,
            fit="good",
            route=CareerRouteCard(
                id=route.id,
                label=route.label,
                where=route.where,
                duration=route.duration,
                cost_min=route.cost.min,
                cost_max=route.cost.max,
                steps=route.steps,
                status="now",
            ),
            earn_after=entry.earn_after,
            pay_start=entry.pay.start,
            pay_basis=entry.pay.basis,
        )

    plan = CareerPlan(
        id=new_id(),
        student_id=sid,
        thread_id=new_id(),
        message_id="msg-00000002",
        lang="en",
        cards=[card("bank_po", "degree_po"), card("ai_engineer", "btech_ai")],
        summary="test",
        catalogue_version=2,
    )
    asyncio.run(_save(settings, plan))
    body = client.get("/careers/me", headers=bearer(token)).json()
    [summary] = body["costs"]
    assert summary["career_id"] == "bank_po" and summary["route_id"] == "degree_po"
    assert summary["has_salary"] and summary["payback_month"] == 1, "an ₹850 fee is earned back at once"
    full = client.get("/careers/bank_po/cost", headers=bearer(token)).json()["routes"][0]
    assert summary["net_high"] == full["net_high"]
