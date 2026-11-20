import asyncio
from typing import Literal

import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver

from kaabil.integrations.graph.runtime import ProfileGraph, build_graph
from kaabil.integrations.graph.state import GuideState, TurnInput
from kaabil.integrations.openrouter import OpenRouterError
from kaabil.shared.common import Workflow
from tests.agent_fakes import GOAL, PROUD, STORY, FakeApi, answer, story_answers

THREAD = "665f1c2ab3e4d5f6a7b8c9d0"
STUDENT = "665f1c2ab3e4d5f6a7b8c9d1"
CONFIG: RunnableConfig = {"configurable": {"thread_id": THREAD}}


async def turn(
    graph: ProfileGraph,
    message_id: str,
    *,
    message: str = "",
    button: Workflow | None = None,
    action: Literal["start", "answer", "agree", "change"] = "answer",
) -> GuideState:
    values: TurnInput = {
        "thread_id": THREAD,
        "student_id": STUDENT,
        "message_id": message_id,
        "lang": "en",
        "action": action,
        "message": message,
        "button": button,
    }
    return GuideState.model_validate(await graph.ainvoke(values, CONFIG))


def test_interview_readback_and_confirmation_execute_real_graph() -> None:
    async def work() -> None:
        api = FakeApi(story_answers())
        graph = build_graph(api, InMemorySaver())
        start = await turn(graph, "message-0001", action="start", button="profile")
        assert (start.stage, start.profile.asked, len(api.model_calls), len(api.decision_calls)) == (
            "interview",
            1,
            0,
            0,
        )
        middle = await turn(graph, "message-0002", message=STORY)
        assert (middle.profile.asked, middle.profile.question_field) == (2, "goals")
        assert middle.profile.fields.skills == ["phone repair"]
        await turn(graph, "message-0003", message=GOAL)
        readback = await turn(graph, "message-0004", message=PROUD)
        assert readback.stage == "readback" and not readback.save_profile
        assert readback.profile.asked == 3
        assert "phone repair" in readback.reply and "work with computers" in readback.reply
        assert {"distress", "route", "agrees"} != set(api.decision_calls[-1]["questions"])
        saved = await turn(graph, "message-0005", action="agree")
        assert saved.stage == "saved" and saved.save_profile and saved.active_agent is None
        assert len(api.model_calls) == 3
        resumed = await turn(graph, "message-0006", action="start", button="profile")
        assert resumed.stage == "saved" and not resumed.save_profile

    asyncio.run(work())


def test_unclear_answer_is_reasked_once_then_skipped_without_inventing_facts() -> None:
    async def work() -> None:
        unclear = {"answers": {"clear_answer": {"type": "noul", "noul": 0.1}}}
        api = FakeApi(decisions=[unclear, unclear])
        graph = build_graph(api, InMemorySaver())
        await turn(graph, "message-0001", action="start", button="profile")
        retry = await turn(graph, "message-0002", message="Um")
        assert retry.profile.asked == 1 and retry.profile.retried
        skipped = await turn(graph, "message-0003", message="Don't know")
        assert skipped.profile.asked == 2 and skipped.profile.question_field == "interests"
        assert skipped.profile.skipped == ["daily_life"] and skipped.profile.fields.daily_life is None
        assert not api.model_calls

    asyncio.run(work())


def test_short_clear_answer_on_a_topic_is_not_reasked() -> None:
    """Scores the real Decider gave in live testing: clear_answer just above or below 0.5 while the
    answer was plainly about interests. It must be used, not re-asked."""

    async def work() -> None:
        on_topic = {
            "answers": {
                "distress": {"type": "noul", "noul": 0.01},
                "clear_answer": {"type": "noul", "noul": 0.48},
                "has_interests": {"type": "noul", "noul": 0.96},
                "has_goals": {"type": "noul", "noul": 0.07},
            }
        }
        liked = "I like electronics and computers."
        api = FakeApi([answer({"interests": ["electronics", "computers"]}, liked)], decisions=[on_topic])
        graph = build_graph(api, InMemorySaver())
        await turn(graph, "message-0001", action="start", button="profile")
        after = await turn(graph, "message-0002", message=liked)
        assert not after.profile.retried
        assert after.profile.fields.interests == ["electronics", "computers"]
        assert after.profile.asked == 2 and "once more" not in after.reply
        assert len(api.model_calls) == 1

    asyncio.run(work())


def test_five_questions_are_a_runtime_limit_even_when_fields_remain_missing() -> None:
    async def work() -> None:
        messages = [
            "I help on the farm",
            "I enjoy games",
            "I fix phones",
            "I want to work",
            "I also want training",
        ]
        api = FakeApi(
            [
                answer({"daily_life": "Helps on the farm"}, messages[0]),
                answer({"interests": ["games"]}, messages[1]),
                answer({"skills": ["phone repair"]}, messages[2]),
                answer({"goals": ["work"]}, messages[3]),
                answer({"goals": ["training"]}, messages[4]),
            ]
        )
        graph = build_graph(api, InMemorySaver())
        await turn(graph, "message-0000", action="start", button="profile")
        states = [
            await turn(graph, f"message-000{number}", message=text) for number, text in enumerate(messages, 1)
        ]
        assert [state.profile.asked for state in states] == [2, 3, 4, 5, 5]
        assert states[-1].stage == "readback" and states[-1].profile.fields.proud_moment is None

    asyncio.run(work())


@pytest.mark.parametrize("at_readback", [False, True])
def test_a_later_answer_to_a_skipped_topic_updates_the_readback(at_readback: bool) -> None:
    async def work() -> None:
        unclear = {"answers": {"clear_answer": {"type": "noul", "noul": 0.1}}}
        fields = {
            "interests": ["electronics"],
            "skills": ["phone repair"],
            "goals": ["work with computers"],
            "proud_moment": "Fixed the school speaker",
        }
        if not at_readback:
            fields["daily_life"] = "Helps on the farm"
        message = " ".join((STORY, GOAL, PROUD))
        api = FakeApi(
            [
                answer(fields, message),
                {
                    "fields": {"daily_life": "Helps on the farm"},
                    "summary": "Daily life added",
                    "evidence": [{"field": "daily_life", "quote": STORY, "is_correction": True}],
                },
            ],
            [unclear, unclear],
        )
        graph = build_graph(api, InMemorySaver())
        await turn(graph, "message-0001", action="start", button="profile")
        await turn(graph, "message-0002", message="Um")
        skipped = await turn(graph, "message-0003", message="I don't know")
        assert skipped.profile.skipped == ["daily_life"]
        result = await turn(graph, "message-0004", message=message)
        if at_readback:
            assert result.stage == "readback" and "Some topics were left unanswered" in result.reply
            result = await turn(graph, "message-0005", message=STORY, action="change")
        assert result.stage == "readback" and result.profile.fields.daily_life == "Helps on the farm"
        assert result.profile.skipped == [] and len(result.profile.covered) == 5
        assert "Some topics were left unanswered" not in result.reply
        assert not result.save_profile

    asyncio.run(work())


def test_active_profile_overrides_a_different_route_and_button() -> None:
    async def work() -> None:
        api = FakeApi(
            [story_answers()[0]],
            [{"answers": {"route": {"type": "choice", "choice": "career", "confidence": 0.99}}}],
        )
        graph = build_graph(api, InMemorySaver())
        await turn(graph, "message-0001", action="start", button="profile")
        state = await turn(graph, "message-0002", message=STORY, button="career")
        assert state.active_agent == "profile" and state.profile.fields.skills == ["phone repair"]

    asyncio.run(work())


def test_distress_overrides_active_profile_and_stops_model_interview() -> None:
    async def work() -> None:
        api = FakeApi(decisions=[{"answers": {"distress": {"type": "noul", "noul": 0.95}}}])
        graph = build_graph(api, InMemorySaver())
        await turn(graph, "message-0001", action="start", button="profile")
        state = await turn(graph, "message-0002", message="I do not feel safe")
        assert state.stage == "alert" and state.alert_teacher and state.active_agent is None
        assert not api.model_calls and not state.save_profile
        assert "told your teacher" not in state.reply.lower()

    asyncio.run(work())


def test_decider_outage_keeps_profile_progress_and_never_assumes_agreement() -> None:
    async def work() -> None:
        api = FakeApi(
            [*story_answers(), {"fields": {}, "evidence": [], "summary": "Please confirm"}],
            [OpenRouterError("down") for _ in range(4)],
        )
        graph = build_graph(api, InMemorySaver())
        await turn(graph, "message-0001", action="start", button="profile")
        await turn(graph, "message-0002", message=STORY)
        await turn(graph, "message-0003", message=GOAL)
        await turn(graph, "message-0004", message=PROUD)
        uncertain = await turn(graph, "message-0005", message="yes")
        assert uncertain.stage == "readback" and not uncertain.save_profile
        assert uncertain.decision is not None and uncertain.decision.failed
        explicit = await turn(graph, "message-0006", action="agree")
        assert explicit.stage == "saved"

    asyncio.run(work())


def test_corrections_preserve_unmentioned_fields_and_use_accepted_facts_for_readback() -> None:
    async def work() -> None:
        correction = "Actually, I want to study nursing instead."
        api = FakeApi(
            [
                *story_answers(),
                {
                    "fields": {"goals": ["study nursing"]},
                    "evidence": [{"field": "goals", "quote": correction, "is_correction": True}],
                    "summary": "A fabricated summary that code must ignore",
                },
            ]
        )
        graph = build_graph(api, InMemorySaver())
        await turn(graph, "message-0001", action="start", button="profile")
        for index, message in enumerate((STORY, GOAL, PROUD), 2):
            await turn(graph, f"message-000{index}", message=message)
        changed = await turn(graph, "message-0005", action="change", message=correction)
        assert changed.profile.fields.goals == ["study nursing"]
        assert changed.profile.fields.skills == ["phone repair"]
        assert "study nursing" in changed.reply and "fabricated" not in changed.reply
        assert not changed.save_profile

    asyncio.run(work())


def test_ungrounded_extractions_do_not_enter_state_and_questions_follow_code_order() -> None:
    async def work() -> None:
        api = FakeApi(
            [
                answer({"skills": ["pilot"]}, "I fly planes", "goals"),
                answer(
                    {"daily_life": "Helps on the farm"}, "I help on the farm", "goals", "What is your income?"
                ),
            ]
        )
        graph = build_graph(api, InMemorySaver())
        await turn(graph, "message-0001", action="start", button="profile")
        ignored = await turn(graph, "message-0002", message="I like games")
        assert ignored.profile.fields.skills == [] and ignored.profile.retried
        state = await turn(graph, "message-0003", message="I help on the farm")
        assert state.profile.question_field == "interests" and "income" not in state.reply

    asyncio.run(work())


def test_a_quoted_explicit_correction_can_remove_a_wrong_goal() -> None:
    async def work() -> None:
        message = "Remove my career goal for now."
        api = FakeApi(
            [
                *story_answers(),
                {
                    "fields": {"goals": []},
                    "summary": "Goal removed",
                    "evidence": [{"field": "goals", "quote": message, "is_correction": True}],
                },
            ]
        )
        graph = build_graph(api, InMemorySaver())
        await turn(graph, "message-0001", action="start", button="profile")
        for index, text in enumerate((STORY, GOAL, PROUD), 2):
            await turn(graph, f"message-000{index}", message=text)
        changed = await turn(graph, "message-0005", message=message, action="change")
        assert changed.profile.fields.goals == [] and "work with computers" not in changed.reply
        assert changed.profile.fields.skills == ["phone repair"] and changed.stage == "readback"

    asyncio.run(work())


def test_a_new_graph_instance_resumes_the_same_checkpoint() -> None:
    async def work() -> None:
        saver = InMemorySaver()
        api = FakeApi([story_answers()[0]])
        graph = build_graph(api, saver)
        await turn(graph, "message-0001", action="start", button="profile")
        await turn(graph, "message-0002", message=STORY)
        resumed = await turn(build_graph(api, saver), "message-0003", action="start", button="profile")
        assert resumed.profile.asked == 2 and resumed.profile.fields.skills == ["phone repair"]
        assert resumed.profile.question_field == "goals" and len(api.model_calls) == 1

    asyncio.run(work())


def test_failed_profile_node_resumes_without_rerunning_guide() -> None:
    async def work() -> None:
        api = FakeApi([OpenRouterError("temporary failure"), story_answers()[0]])
        graph = build_graph(api, InMemorySaver())
        await turn(graph, "message-0001", action="start", button="profile")
        with pytest.raises(OpenRouterError):
            await turn(graph, "message-0002", message=STORY)
        assert (await graph.aget_state(CONFIG)).next == ("profile",)
        resumed = GuideState.model_validate(await graph.ainvoke(None, CONFIG))
        assert resumed.profile.asked == 2 and resumed.profile.fields.skills == ["phone repair"]
        assert len(api.decision_calls) == 1

    asyncio.run(work())


@pytest.mark.parametrize("button", [None, "career", "eligibility"])
def test_unimplemented_routes_provide_an_honest_choice(button: Workflow | None) -> None:
    async def work() -> None:
        api = FakeApi()
        graph = build_graph(api, InMemorySaver())
        state = await turn(graph, "message-0001", action="start", button=button)
        assert state.stage == "choose" and not api.model_calls
        expected = {
            None: ["profile", "career", "eligibility"],
            "career": ["profile"],  # Plan my path needs a saved profile first
            "eligibility": ["profile"],  # Find money needs a saved profile first
        }
        assert state.buttons == expected[button]

    asyncio.run(work())
