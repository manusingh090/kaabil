"""Plan my path over real HTTP, auth, graph checkpoints and MongoDB (scripted model answers)."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from kaabil.core.config import OpenRouterSettings, Settings
from kaabil.main import create_app
from kaabil.repositories.career_repository import CareerRepository
from kaabil.repositories.mongo import connect, ensure_indexes
from kaabil.services.catalogue_service import seed_careers
from scripts.seed_careers import read_catalogue
from tests.agent_fakes import FakeApi, story_answers
from tests.career_fakes import ConceptEmbedder
from tests.conftest import MONGO_URL
from tests.search_wait import ready_search, until
from tests.test_career_graph import PICKS, facts_out
from tests.test_chat_api import bearer, install_api, interview, login, send

FACTS_TEXT = (
    "I am in Class 12 Science with Biology in Satara, Maharashtra. I am 17 and can study in my district."
)
FACTS = facts_out(
    studies={
        "course_level": "school",
        "class_level": 12,
        "course_name": None,
        "year_of_study": None,
        "district": "Satara",
        "state": "Maharashtra",
        "quote": FACTS_TEXT,
    },
    school_stream="science_pcb",
    age=17,
    can_relocate="district",
    quote=FACTS_TEXT,
)


EMBEDDER = ConceptEmbedder()
CATALOGUE = {c.id: c for c in read_catalogue().careers}


async def _seed(settings: Settings) -> None:
    client = connect(settings.mongo_url)
    try:
        db = client[settings.mongo_db]
        await ensure_indexes(db)
        await seed_careers(CareerRepository(db), read_catalogue(), EMBEDDER)
        await ready_search(db, "careers")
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
def career_api(monkeypatch: pytest.MonkeyPatch) -> FakeApi:
    fake = FakeApi([*story_answers(), FACTS, PICKS])
    install_api(monkeypatch, fake)
    return fake


@pytest.fixture
def client(settings: Settings, career_api: FakeApi, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr("kaabil.services.embedding_service.make_embedder", lambda _settings: EMBEDDER)
    asyncio.run(_seed(settings))
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def saved_profile(client: TestClient) -> str:
    token: str = login(client)["access_token"]
    thread_id = interview(client, token)
    assert send(client, token, thread_id=thread_id, action="agree").json()["stage"] == "saved"
    return token


def planned(client: TestClient) -> tuple[str, dict[str, Any]]:
    token = saved_profile(client)
    ask = send(client, token, action="start", button="career")
    assert ask.status_code == 200, ask.text
    body = ask.json()
    assert (body["stage"], body["workflow"]) == ("career_questions", "career")
    assert "class or course" in body["reply_text"] and "how old" in body["reply_text"]
    thread = body["thread_id"]
    back = send(client, token, thread_id=thread, text=FACTS_TEXT).json()
    assert back["stage"] == "career_readback" and back["readback"] == back["reply_text"]
    assert "Science with Biology" in back["readback"]
    result = send(client, token, thread_id=thread, action="agree")
    assert result.status_code == 200, result.text
    return token, result.json()


def test_plan_my_path_from_a_saved_profile(client: TestClient, career_api: FakeApi) -> None:
    token, result = planned(client)
    assert (result["stage"], result["workflow"], result["progress"]) == ("career_results", "career", None)
    cards = [c for c in result["cards"] if c["kind"] == "career"]
    # Candidates came from MongoDB vector search: the closest path in meaning to "phone repair,
    # electronics" leads the shortlist the model chose from.
    shortlist = [line["id"] for line in career_api.model_calls[-1]["context"]["shortlist"]]
    assert shortlist[0] == "mobile_repair", shortlist
    # The model's picks keep their order; a pick the search did not find is dropped.
    picks = cast(list[dict[str, Any]], PICKS["picks"])
    found = [p["career_id"] for p in picks if p["career_id"] in shortlist]
    assert found and [c["card"]["career_id"] for c in cards][: len(found)] == found
    first = CATALOGUE[found[0]]
    route = next(r for r in first.routes if r.id == cards[0]["card"]["route"]["id"])
    assert cards[0]["card"]["route"]["cost_max"] == route.cost.max  # from the catalogue, never the model
    assert sum(1 for c in cards if not c["card"]["stem"]) >= 2

    profile = client.get("/profile/me", headers=bearer(token)).json()
    facts = {f["key"]: f["value"] for f in profile["facts"] if f["confirmed"]}
    assert facts["school_stream"] == "science_pcb" and facts["age"] == 17
    assert facts["can_relocate"] == "district" and facts["class_level"] == 12
    assert profile["status"] == "waiting_teacher"  # career facts do not touch the teacher's check
    # Know me had no studies here, so Plan my path's class and place now show on the card too.
    assert (profile["card"]["studies"], profile["card"]["place"]) == ("Class 12", "Satara, Maharashtra")

    plan = client.get("/careers/me", headers=bearer(token))
    assert plan.status_code == 200
    assert [c["career_id"] for c in plan.json()["cards"]] == [c["card"]["career_id"] for c in cards]
    assert plan.json()["ruled_out"] is not None

    path = client.get("/careers/nurse", headers=bearer(token)).json()
    statuses = {r["id"]: r["status"] for r in path["routes"]}
    assert statuses["bsc_nursing"] == "after_current"  # Class 12 Science with Biology
    assert path["ladder"] and path["sources"] and path["pay"]["basis"] in {"official", "estimate"}
    police = client.get("/careers/state_police", headers=bearer(token)).json()
    assert police["state_link"]["name"].startswith("Maharashtra")
    assert client.get("/careers/no_such_path", headers=bearer(token)).status_code == 404


def test_not_fit_is_left_out_when_the_plan_is_made_again(client: TestClient, career_api: FakeApi) -> None:
    token, _ = planned(client)
    feedback = client.post(
        "/careers/me/feedback",
        json={"career_id": "software_developer", "verdict": "not_fit", "reason": "I don't like coding"},
        headers=bearer(token),
    )
    assert feedback.status_code == 200 and feedback.json()["excluded"] == ["software_developer"]
    career_api.outputs.append(PICKS)
    again = send(client, token, action="start", button="career").json()
    assert again["stage"] == "career_results"  # nothing left to ask
    assert "software_developer" not in [c["card"]["career_id"] for c in again["cards"]]
    shortlist = {line["id"] for line in career_api.model_calls[-1]["context"]["shortlist"]}
    assert "software_developer" not in shortlist
    assert client.get("/careers/me", headers=bearer(token)).json()["excluded"] == ["software_developer"]
    unknown = client.post(
        "/careers/me/feedback",
        json={"career_id": "no_such_path", "verdict": "interested"},
        headers=bearer(token),
    )
    assert unknown.status_code == 404


def test_plan_my_path_before_know_me(client: TestClient, career_api: FakeApi) -> None:
    token = login(client)["access_token"]
    body = send(client, token, action="start", button="career").json()
    assert (body["stage"], body["buttons"]) == ("choose", ["profile"])
    assert client.get("/careers/me", headers=bearer(token)).status_code == 404
    assert not career_api.model_calls


def test_facts_endpoint_confirms_only_plan_my_path_facts(client: TestClient, career_api: FakeApi) -> None:
    token = login(client)["access_token"]
    facts = {"facts": [{"key": "age", "value": 16, "said_as": "sixteen"}]}
    assert client.post("/profile/me/facts", json=facts, headers=bearer(token)).status_code == 404
    token = saved_profile(client)
    ok = client.post(
        "/profile/me/facts",
        json={"facts": [{"key": "age", "value": 16}, {"key": "can_relocate", "value": "state"}]},
        headers=bearer(token),
    )
    assert ok.status_code == 200
    confirmed = {f["key"]: f["value"] for f in ok.json()["facts"] if f["confirmed"]}
    assert confirmed == {"age": 16, "can_relocate": "state"}
    for bad in (
        {"key": "family_income_inr_year", "value": 100000},  # sensitive: only Find money, with consent
        {"key": "age", "value": 99},
        {"key": "school_stream", "value": "biology"},
    ):
        response = client.post("/profile/me/facts", json={"facts": [bad]}, headers=bearer(token))
        assert response.status_code == 422, bad


def test_deleting_the_profile_deletes_the_plan_and_feedback(client: TestClient, career_api: FakeApi) -> None:
    token, _ = planned(client)
    client.post(
        "/careers/me/feedback", json={"career_id": "nurse", "verdict": "interested"}, headers=bearer(token)
    )
    assert client.delete("/profile/me", headers=bearer(token)).status_code == 204
    assert client.get("/careers/me", headers=bearer(token)).status_code == 404


def test_career_endpoints_need_a_student(client: TestClient) -> None:
    assert client.get("/careers/me").status_code == 401
    assert client.get("/careers/nurse").status_code == 401


def test_facts_that_leave_studies_alone_keep_the_card_and_check(client: TestClient) -> None:
    token = saved_profile(client)
    before = client.get("/profile/me", headers=bearer(token)).json()
    body = {"facts": [{"key": "age", "value": 18}, {"key": "can_relocate", "value": "state"}]}
    after = client.post("/profile/me/facts", json=body, headers=bearer(token)).json()
    assert after["card"] == before["card"] and after["status"] == before["status"]


def test_a_reseed_shows_in_plan_my_path_without_a_restart(
    client: TestClient, career_api: FakeApi, settings: Settings
) -> None:
    token, _ = planned(client)
    shortlist = {line["id"] for line in career_api.model_calls[-1]["context"]["shortlist"]}
    assert "phone_repair_shop" not in shortlist

    catalogue = read_catalogue()
    mobile = next(c for c in catalogue.careers if c.id == "mobile_repair")
    shop = mobile.model_copy(
        update={"id": "phone_repair_shop", "summary": "Run a smartphone repair counter."}
    )
    bigger = catalogue.model_copy(
        update={"version": catalogue.version + 1, "careers": [*catalogue.careers, shop]}
    )

    async def reseed() -> None:
        db_client = connect(settings.mongo_url)
        try:
            careers = CareerRepository(db_client[settings.mongo_db])
            await seed_careers(careers, bigger, EMBEDDER)
            [vector] = await EMBEDDER.embed(["phone repair"])

            async def found() -> list[str]:
                return [h.entry.id for h in await careers.search(vector, ["class_8", "class_10"], limit=60)]

            await until(found, lambda ids: "phone_repair_shop" in ids, "the new path in the index")
        finally:
            await db_client.close()

    asyncio.run(reseed())  # while the API keeps running
    career_api.outputs.append(PICKS)
    again = send(client, token, action="start", button="career").json()
    assert again["stage"] == "career_results"
    shortlist = {line["id"] for line in career_api.model_calls[-1]["context"]["shortlist"]}
    assert "phone_repair_shop" in shortlist
    assert client.get("/careers/phone_repair_shop", headers=bearer(token)).status_code == 200
