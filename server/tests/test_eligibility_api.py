"""Find money over real HTTP, auth, graph checkpoints and MongoDB (scripted model answers)."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from kaabil.core.config import OpenRouterSettings, Settings
from kaabil.integrations.embeddings import FakeEmbedder
from kaabil.main import create_app
from kaabil.repositories.mongo import connect, ensure_indexes
from kaabil.repositories.scheme_repository import SchemeRepository
from kaabil.services.catalogue_service import seed_schemes
from scripts.seed_schemes import read_schemes
from tests.agent_fakes import FakeApi, story_answers
from tests.conftest import MONGO_URL
from tests.test_chat_api import bearer, install_api, interview, login, send
from tests.test_eligibility_graph import RAHUL_SAYS, facts

RAHUL_FACTS = facts(
    study_mode="distance",
    institution_type="government",
    class12_percentile=85,
    holds_other_scholarship=False,
    family_income_inr_year=300000,
    gender="male",
    quote=RAHUL_SAYS,
)


async def _seed(settings: Settings) -> None:
    client = connect(settings.mongo_url)
    try:
        db = client[settings.mongo_db]
        await ensure_indexes(db)
        await seed_schemes(SchemeRepository(db), read_schemes(), FakeEmbedder())
    finally:
        await client.close()


@pytest.fixture
def settings(mongo_db_name: str) -> Settings:
    return Settings(
        env="test",
        mongo_url=MONGO_URL,
        mongo_db=mongo_db_name,
        openrouter=OpenRouterSettings(api_key="test-key-no-network"),
    )


@pytest.fixture
def money_api(monkeypatch: pytest.MonkeyPatch) -> FakeApi:
    fake = FakeApi([*story_answers(), RAHUL_FACTS])
    install_api(monkeypatch, fake)
    return fake


@pytest.fixture
def client(settings: Settings, money_api: FakeApi) -> Iterator[TestClient]:
    asyncio.run(_seed(settings))  # the graph loads the catalogue once, at start
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def checked(client: TestClient) -> tuple[str, dict[str, Any]]:
    token: str = login(client)["access_token"]
    thread = interview(client, token)
    assert send(client, token, thread_id=thread, action="agree").json()["stage"] == "saved"
    consent = send(client, token, action="start", button="eligibility").json()
    assert (consent["stage"], consent["workflow"]) == ("eligibility_consent", "eligibility")
    tid = consent["thread_id"]
    ask = send(client, token, thread_id=tid, action="agree").json()
    assert ask["stage"] == "eligibility_questions"
    assert [c["id"] for c in ask["choices"]] == ["regular", "distance", "skip"]
    back = send(client, token, thread_id=tid, text=RAHUL_SAYS).json()
    assert back["stage"] == "eligibility_readback" and back["readback"] == back["reply_text"]
    done = send(client, token, thread_id=tid, action="agree")
    assert done.status_code == 200, done.text
    return token, done.json()


def test_find_money_end_to_end(client: TestClient) -> None:
    token, done = checked(client)
    assert (done["stage"], done["workflow"]) == ("eligibility_results", "eligibility")
    cards = [c["result"] for c in done["cards"] if c["kind"] == "scheme"]
    assert {c["scheme_id"] for c in cards} == {s.id for s in read_schemes().schemes}
    csss = next(c for c in cards if c["scheme_id"] == "pm_usp_csss")
    assert csss["status"] == "not_eligible" and csss["apply_url"] == "https://scholarships.gov.in/"

    me = client.get("/me", headers=bearer(token)).json()
    assert me["sensitive_consent_at"] is not None, "consent is recorded"
    profile = client.get("/profile/me", headers=bearer(token)).json()
    saved = {f["key"]: f for f in profile["facts"]}
    assert saved["family_income_inr_year"]["value"] == 300000 and saved["family_income_inr_year"]["confirmed"]
    assert saved["study_mode"]["value"] == "distance" and saved["family_income_inr_year"]["said_as"]
    assert profile["card"]["strengths"] == ["phone repair"], "private facts never reach the card"

    latest = client.get("/eligibility/me", headers=bearer(token))
    assert latest.status_code == 200
    assert [r["scheme_id"] for r in latest.json()["results"]] == [c["scheme_id"] for c in cards]


def test_scheme_endpoints_are_public_and_from_the_catalogue(client: TestClient) -> None:
    listed = client.get("/schemes")
    assert listed.status_code == 200 and len(listed.json()) == 4
    one = client.get("/schemes/pm_usp_csss").json()
    assert one["clauses"][1]["text"].startswith("Pursuing regular degree courses")
    assert client.get("/schemes/no_such_scheme").status_code == 404


def test_find_money_results_go_with_the_profile(client: TestClient) -> None:
    token, _ = checked(client)
    assert client.delete("/profile/me", headers=bearer(token)).status_code == 204
    assert client.get("/eligibility/me", headers=bearer(token)).status_code == 404


def test_eligibility_needs_a_student(client: TestClient) -> None:
    assert client.get("/eligibility/me").status_code == 401
    token = login(client)["access_token"]
    missing = client.get("/eligibility/me", headers=bearer(token))
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "eligibility_not_found"


def test_a_tapped_choice_answers_the_question(client: TestClient) -> None:
    token: str = login(client)["access_token"]
    thread = interview(client, token)
    send(client, token, thread_id=thread, action="agree")
    tid = send(client, token, action="start", button="eligibility").json()["thread_id"]
    send(client, token, thread_id=tid, action="agree")  # consent
    nxt = send(client, token, thread_id=tid, choice="regular")
    assert nxt.status_code == 200, nxt.text
    assert nxt.json()["reply_text"].startswith("Is your college")
    assert [c["id"] for c in nxt.json()["choices"]] == ["government", "aided", "private", "skip"]
    both = send(client, token, thread_id=tid, choice="private", text="private")
    assert both.status_code == 422, "a choice is sent alone"
    bad = send(client, token, thread_id=tid, choice="Not A Slug")
    assert bad.status_code == 422
