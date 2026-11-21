"""Know me asks name and age first, checks age against the class, asks which answer is right when a
later answer contradicts an earlier one, and answers an off-topic question briefly."""

import asyncio
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from kaabil.core.config import Settings
from kaabil.integrations.agents.profile import IntroOut
from kaabil.integrations.agents.profile_runtime import STUDIES_QUESTION, age_fits, intro_from
from kaabil.integrations.graph.runtime import build_graph
from kaabil.main import create_app
from kaabil.shared.domain import Studies
from tests.agent_fakes import GOAL, PROUD, STORY, FakeApi, answer, story_answers
from tests.test_chat_api import bearer, install_api, login, send
from tests.test_chat_api import settings as settings
from tests.test_profile_graph import turn
from tests.test_studies import BCOM, STUDIES

pytestmark = [pytest.mark.intro, pytest.mark.studies]

SAYS = "My name is Rahul and I am 20 years old."
INTRO = {"name": "Rahul", "age": 20, "quote": SAYS}
FIRST = "First, what is your name, and how old are you?"


def test_name_and_age_are_checked_by_code() -> None:
    assert intro_from(IntroOut.model_validate(INTRO), SAYS) == ("Rahul", 20)
    assert intro_from(IntroOut(name="Rahul", age=20, quote="I am Ravi"), SAYS) == (None, None), "not quoted"
    assert intro_from(IntroOut(name="R2-D2", age=9, quote=SAYS), SAYS) == (None, None), "bad name, too young"
    assert intro_from(IntroOut(name="Rahul Patil", age=36, quote=SAYS), SAYS) == ("Rahul Patil", None)
    bcom = Studies(course_level="ug", course_name="B.Com", year_of_study=2)
    assert age_fits(20, bcom) and not age_fits(14, bcom)
    assert age_fits(15, Studies(course_level="school", class_level=10))
    assert not age_fits(30, Studies(course_level="school", class_level=9))
    assert age_fits(None, bcom) and age_fits(40, Studies())


def test_name_and_age_come_first_and_are_read_back() -> None:
    async def work() -> None:
        api = FakeApi([INTRO, BCOM, *story_answers()])
        graph = build_graph(api, InMemorySaver())
        start = await turn(graph, "message-0001", action="start", button="profile")
        assert start.reply == FIRST and start.profile.asked == 0
        studies = await turn(graph, "message-0002", message=SAYS)
        assert studies.reply == STUDIES_QUESTION and studies.profile.asked == 0, "not one of the five"
        assert (studies.profile.name, studies.profile.age) == ("Rahul", 20)
        await turn(graph, "message-0003", message=STUDIES)
        await turn(graph, "message-0004", message=STORY)
        await turn(graph, "message-0005", message=GOAL)
        back = await turn(graph, "message-0006", message=PROUD)
        assert back.stage == "readback"
        assert back.reply.startswith("Your name is Rahul. Your age is 20 years. You are studying B.Com")

    asyncio.run(work())


def test_an_age_that_does_not_fit_the_course_is_asked_once_more() -> None:
    async def work() -> None:
        young = "I am Rahul, 14 years old."
        api = FakeApi(
            [
                {"name": "Rahul", "age": 14, "quote": young},
                BCOM,
                {"name": None, "age": 20, "quote": "20"},
            ]
        )
        graph = build_graph(api, InMemorySaver())
        await turn(graph, "message-0001", action="start", button="profile")
        await turn(graph, "message-0002", message=young)
        check = await turn(graph, "message-0003", message=STUDIES)
        assert check.reply.startswith("Just to check: you said your age is 14 years and you are in B.Com")
        assert check.profile.age is None, "a doubtful age is not kept"
        fixed = await turn(graph, "message-0004", message="20")
        assert fixed.profile.age == 20 and fixed.profile.question_field == "daily_life"

    asyncio.run(work())


def test_a_contradiction_is_asked_about_and_an_off_topic_question_answered() -> None:
    async def work() -> None:
        twelve = "I am in class 12 and help on the farm."
        contradicting = answer({"daily_life": "Helps on the farm"}, twelve, "interests") | {
            "conflict": "earlier you said B.Com, year 2, now class 12",
            "conflict_quote": "I am in class 12",
        }
        asking = "What is Kaabil?"
        off_topic = answer({}, asking) | {
            "off_topic_reply": "Kaabil helps you find your strengths and paths."
        }
        api = FakeApi(
            [
                INTRO,
                BCOM,
                contradicting,
                {"name": None, "age": None, "quote": None},
                {
                    "course_level": "ug",
                    "course_name": "B.Com",
                    "year_of_study": 2,
                    "quote": "B.Com second year",
                },
                off_topic,
            ]
        )
        graph = build_graph(api, InMemorySaver())
        await turn(graph, "message-0001", action="start", button="profile")
        await turn(graph, "message-0002", message=SAYS)
        await turn(graph, "message-0003", message=STUDIES)
        which = await turn(graph, "message-0004", message=twelve)
        assert (
            which.reply == "Just to check: earlier you said B.Com, year 2, now class 12. Which one is right?"
        )
        assert which.profile.fields.daily_life == "Helps on the farm", "the rest of the answer is kept"
        settled = await turn(graph, "message-0005", message="B.Com second year")
        assert (
            settled.profile.studies.course_name == "B.Com" and settled.profile.question_field == "interests"
        )
        asked = settled.profile.asked
        reply = await turn(graph, "message-0006", message=asking)
        assert reply.reply == "Kaabil helps you find your strengths and paths. " + settled.reply
        assert reply.profile.asked == asked and not reply.profile.retried, "not a re-ask, not a question"

    asyncio.run(work())


# ---------------------------------------------------------------- saving


@pytest.fixture
def intro_api(monkeypatch: pytest.MonkeyPatch) -> FakeApi:
    fake = FakeApi([INTRO, BCOM, *story_answers()])
    install_api(monkeypatch, fake)
    return fake


@pytest.fixture
def client(settings: Settings, intro_api: FakeApi) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def test_name_goes_on_the_account_and_age_is_a_confirmed_fact(client: TestClient) -> None:
    token = login(client)["access_token"]
    first: dict[str, Any] = send(client, token, action="start", button="profile").json()
    assert first["reply_text"] == FIRST
    thread = first["thread_id"]
    for text in (SAYS, STUDIES, STORY, GOAL, PROUD):
        assert send(client, token, thread_id=thread, text=text).status_code == 200
    assert send(client, token, thread_id=thread, action="agree").json()["stage"] == "saved"

    assert client.get("/me", headers=bearer(token)).json()["name"] == "Rahul"
    profile = client.get("/profile/me", headers=bearer(token)).json()
    age = next(f for f in profile["facts"] if f["key"] == "age")
    assert (age["value"], age["confirmed"]) == (20, True)
    assert profile["card"]["first_name"] == "Rahul"
