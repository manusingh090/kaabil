"""Know me asks what and where the student studies first, outside the five questions.

The answer is checked by code (exact quote, allowed values), read back, saved as confirmed facts,
shown on the Kaabil Card, and editable with PUT /profile/me/studies.
"""

import asyncio
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from kaabil.core.config import Settings
from kaabil.integrations.agents.profile import StudiesOut
from kaabil.integrations.agents.profile_runtime import STUDIES_QUESTION, studies_from
from kaabil.integrations.graph.runtime import build_graph
from kaabil.main import create_app
from kaabil.shared.domain import Fact, Studies, merge_study_facts
from tests.agent_fakes import GOAL, PROUD, STORY, FakeApi, story_answers
from tests.test_chat_api import bearer, install_api, login, send
from tests.test_chat_api import settings as settings
from tests.test_profile_graph import turn

pytestmark = pytest.mark.studies

STUDIES = "I am in B.Com second year at a college in Satara, Maharashtra."
BCOM = {
    "course_level": "ug",
    "class_level": None,
    "course_name": "B.Com",
    "year_of_study": 2,
    "district": "Satara",
    "state": "Maharashtra",
    "quote": STUDIES,
}


def studies_out(**changes: Any) -> dict[str, Any]:
    return {**BCOM, **changes}


# ---------------------------------------------------------------- checking the model's answer


def test_only_quoted_in_range_values_are_kept() -> None:
    assert studies_from(StudiesOut.model_validate(studies_out()), STUDIES) == Studies(
        course_level="ug", course_name="B.Com", year_of_study=2, district="Satara", state="Maharashtra"
    )
    invented = StudiesOut.model_validate(studies_out(quote="I study B.Tech in Pune"))
    assert studies_from(invented, STUDIES).is_empty(), "a quote that is not in the answer is a guess"
    bad = StudiesOut.model_validate(studies_out(year_of_study=9, district="  ", course_level=None))
    assert studies_from(bad, STUDIES) == Studies(course_name="B.Com", state="Maharashtra")


def test_a_school_class_drops_any_college_course() -> None:
    said = "I am in class 10 in Satara"
    school = StudiesOut.model_validate(
        {"class_level": 10, "course_name": "B.Com", "year_of_study": 2, "district": "Satara", "quote": said}
    )
    previous = Studies(course_level="ug", course_name="B.Com", year_of_study=2, state="Maharashtra")
    assert studies_from(school, said, previous) == Studies(
        course_level="school", class_level=10, district="Satara", state="Maharashtra"
    )
    not_school = StudiesOut.model_validate({"class_level": 8, "quote": "class 8"})
    assert studies_from(not_school, "class 8").is_empty(), "only classes 9 to 12"


def test_labels_and_facts() -> None:
    studies = Studies(course_level="ug", course_name="B.Com", year_of_study=2, district="Satara")
    assert (studies.label(), studies.place()) == ("B.Com, year 2", "Satara")
    assert Studies(course_level="iti").label() == "ITI" and Studies().label() is None
    assert Studies(class_level=10, course_level="school").label() == "Class 10"
    other = Fact(key="family_income_inr_year", value=300000, confirmed=True)
    old = Fact(key="state", value="Goa", confirmed=True)
    merged = merge_study_facts([other, old], studies)
    assert merged[0] == other and {f.key for f in merged} == {
        "family_income_inr_year",
        "course_level",
        "course_name",
        "year_of_study",
        "district",
    }, "the old state is replaced, other facts are kept"
    assert Studies.from_facts(merged) == studies


# ---------------------------------------------------------------- the interview


def test_studies_come_first_and_do_not_count_as_a_question() -> None:
    async def work() -> None:
        api = FakeApi([studies_out(), *story_answers()])
        graph = build_graph(api, InMemorySaver())
        start = await turn(graph, "message-0001", action="start", button="profile")
        assert start.reply == STUDIES_QUESTION and start.profile.asked == 0
        first = await turn(graph, "message-0002", message=STUDIES)
        assert first.profile.asked == 1 and first.profile.question_field == "daily_life"
        assert first.profile.studies.course_name == "B.Com" and not first.profile.asking_studies
        await turn(graph, "message-0003", message=STORY)
        await turn(graph, "message-0004", message=GOAL)
        readback = await turn(graph, "message-0005", message=PROUD)
        assert readback.stage == "readback" and readback.profile.asked == 3
        assert readback.reply.startswith("You are studying B.Com, year 2 in Satara, Maharashtra.")
        assert [call["schema"] for call in api.model_calls][:1] == ["StudiesOut"]

    asyncio.run(work())


def test_no_usable_studies_answer_is_asked_once_more_then_skipped() -> None:
    async def work() -> None:
        nothing = {"quote": None}
        api = FakeApi([nothing, nothing])
        graph = build_graph(api, InMemorySaver())
        await turn(graph, "message-0001", action="start", button="profile")
        again = await turn(graph, "message-0002", message="Hmm")
        assert again.reply.startswith("Let's try that once more.") and again.profile.asking_studies
        moved_on = await turn(graph, "message-0003", message="Not sure")
        assert moved_on.profile.question_field == "daily_life" and moved_on.profile.asked == 1
        assert moved_on.profile.studies.is_empty()

    asyncio.run(work())


def test_studies_can_be_corrected_at_the_readback() -> None:
    async def work() -> None:
        fix = "No, my college is in Sangli district."
        correction = {
            "fields": {},
            "summary": "District changed",
            "evidence": [],
            "studies": {"district": "Sangli", "quote": fix},
        }
        api = FakeApi([studies_out(), *story_answers(), correction])
        graph = build_graph(api, InMemorySaver())
        await turn(graph, "message-0001", action="start", button="profile")
        for number, text in enumerate((STUDIES, STORY, GOAL, PROUD), 2):
            await turn(graph, f"message-000{number}", message=text)
        changed = await turn(graph, "message-0006", message=fix, action="change")
        assert changed.profile.studies.district == "Sangli" and changed.profile.studies.course_name == "B.Com"
        assert "Sangli, Maharashtra" in changed.reply and changed.profile.fields.skills == ["phone repair"]

    asyncio.run(work())


# ---------------------------------------------------------------- saved profile and editing


@pytest.fixture
def client(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    install_api(monkeypatch, FakeApi([studies_out(), *story_answers()]))
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def saved_with_studies(client: TestClient, token: str) -> dict[str, Any]:
    thread_id = send(client, token, action="start", button="profile").json()["thread_id"]
    for text in (STUDIES, STORY, GOAL, PROUD):
        response = send(client, token, thread_id=thread_id, text=text)
        assert response.status_code == 200, response.text
    assert response.json()["progress"] == {"asked": 3, "max": 5}
    saved = send(client, token, thread_id=thread_id, action="agree")
    assert saved.status_code == 200, saved.text
    card = saved.json()["cards"][0]["card"]
    assert (card["studies"], card["place"]) == ("B.Com, year 2", "Satara, Maharashtra")
    profile: dict[str, Any] = client.get("/profile/me", headers=bearer(token)).json()
    return profile


def test_confirmed_studies_are_saved_as_facts_and_on_the_card(client: TestClient) -> None:
    token = login(client)["access_token"]
    profile = saved_with_studies(client, token)
    assert profile["studies"]["course_name"] == "B.Com" and profile["studies"]["district"] == "Satara"
    facts = {f["key"]: f for f in profile["facts"]}
    assert facts["year_of_study"]["value"] == 2 and all(f["confirmed"] for f in facts.values())
    public = client.get(f"/cards/{profile['card']['share_code']}").json()["card"]
    assert public["studies"] == "B.Com, year 2" and public["place"] == "Satara, Maharashtra"


def test_editing_studies_updates_the_card_and_waits_for_the_teacher(client: TestClient) -> None:
    token = login(client)["access_token"]
    code = saved_with_studies(client, token)["card"]["share_code"]
    body = {"course_level": "school", "class_level": 12, "district": "Satara", "state": "Maharashtra"}
    edited = client.put("/profile/me/studies", json=body, headers=bearer(token))
    assert edited.status_code == 200, edited.text
    out = edited.json()
    assert out["studies"]["course_name"] is None and out["studies"]["class_level"] == 12
    assert out["card"]["studies"] == "Class 12" and out["card"]["share_code"] == code
    assert out["card"]["strengths"] == ["phone repair"] and out["status"] == "waiting_teacher"
    assert {f["key"] for f in out["facts"]} == {"course_level", "class_level", "district", "state"}
    renamed = client.patch(
        "/profile/me", json={"fields": out["fields"] | {"goals": ["teacher"]}}, headers=bearer(token)
    )
    assert renamed.json()["card"]["studies"] == "Class 12", "editing the five fields keeps the studies"


def test_studies_edit_checks_values_and_needs_a_profile(client: TestClient) -> None:
    token = login(client)["access_token"]
    assert (
        client.put("/profile/me/studies", json={"class_level": 10}, headers=bearer(token)).status_code == 404
    )
    assert (
        client.put("/profile/me/studies", json={"class_level": 13}, headers=bearer(token)).status_code == 422
    )
    assert client.put("/profile/me/studies", json={"income": 1}, headers=bearer(token)).status_code == 422
    assert client.put("/profile/me/studies", json={}).status_code == 401


def test_an_interest_that_is_also_a_skill_is_shown_once() -> None:
    from kaabil.shared.domain import KaabilCard, ProfileFields

    fields = ProfileFields(skills=["fixing mobile phones", "soldering"], interests=["Soldering", "cricket"])
    assert fields.interests == ["cricket"]
    saved = ProfileFields.model_validate({"skills": ["computers"], "interests": ["computers"]})
    assert saved.interests == [], "profiles saved before the rule are cleaned when read"
    card = KaabilCard(first_name="R", strengths=["कंप्यूटर"], interests=["कंप्यूटर", "क्रिकेट"], goals=[])
    assert card.interests == ["क्रिकेट"], "a translated card is cleaned too"
