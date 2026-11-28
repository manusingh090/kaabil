"""Plan my path through the real graph with scripted model answers (no API credits)."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Literal

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver

from kaabil.integrations.agents.career_runtime import NEED_PROFILE, NO_CATALOGUE, strip_money
from kaabil.integrations.graph.runtime import ProfileGraph, build_graph
from kaabil.integrations.graph.state import GuideState, TurnInput
from kaabil.integrations.openrouter import OpenRouterError
from kaabil.shared.common import Workflow
from scripts.seed_careers import read_catalogue
from tests.agent_fakes import FakeApi
from tests.career_fakes import RankedSearch

THREAD = "665f1c2ab3e4d5f6a7b8c9d0"
STUDENT = "665f1c2ab3e4d5f6a7b8c9d1"
CONFIG: RunnableConfig = {"configurable": {"thread_id": THREAD}}
CATALOGUE = read_catalogue().careers
FIRST = ["iti_electrician", "mobile_repair", "solar_technician", "software_developer", "nurse"]
"""What vector search returns first for these tests (they are about the agent's flow; ranking by
meaning is tested against MongoDB in test_career_search.py). The nurse path is there to check that a
route the rules block is replaced by an allowed one."""


def ranked(**kwargs: Any) -> RankedSearch:
    return RankedSearch(CATALOGUE, first=kwargs.pop("first", FIRST), **kwargs)


FIELDS = {
    "daily_life": "helping father on the farm, repairing phones in the evening",
    "interests": ["electronics"],
    "skills": ["phone repair"],
    "goals": ["become an electrician"],
    "proud_moment": "fixed the school speaker",
}
STUDIES = {"course_level": "school", "class_level": 12, "district": "Satara", "state": "Maharashtra"}
KNOWN: dict[str, Any] = {
    "profile_saved": True,
    "fields": FIELDS,
    "studies": STUDIES,
    "facts": dict(STUDIES),
    "excluded": [],
}
FACTS_ANSWER = "I took Science with Maths, I am 17 and I can go anywhere in my state"


def facts_out(**values: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"studies": None, "school_stream": None, "age": None, "can_relocate": None}
    return out | values


def pick(cid: str, route: str, fit: str = "good", **extra: Any) -> dict[str, Any]:
    return {
        "career_id": cid,
        "route_id": route,
        "fit": fit,
        "why": extra.get("why", [{"point": "You already repair phones.", "quote": "phone repair"}]),
        "watch_out": extra.get("watch_out"),
        "first_steps": extra.get("first_steps", ["Visit the ITI in Satara"]),
        "headline": extra.get("headline"),
    }


PICKS = {
    "picks": [
        pick(
            "iti_electrician",
            "iti",
            "strong",
            why=[
                {"point": "You fix things with your hands.", "quote": "fixed the school speaker"},
                {"point": "You love wires.", "quote": "words the student never said"},
            ],
            watch_out="Fees are ₹40,000 at private ITIs and only 60% pass.",
            first_steps=["Earn 20000 per month as a helper", "Visit the ITI in Satara"],
        ),
        pick("software_developer", "btech"),
        pick("mobile_repair", "short_course"),
        pick("nurse", "bsc_nursing"),  # blocked for Science with Maths: the rules' route must be used
        pick("not_a_real_career", "x"),
    ],
    "summary": "Electrician, software developer and mobile repair fit you. Fees start at Rs 5000.",
    "profile_read": "Class 12 science, repairs phones, wants to be an electrician.",
}


async def turn(
    graph: ProfileGraph,
    message_id: str,
    *,
    message: str = "",
    button: Workflow | None = None,
    action: Literal["start", "answer", "agree", "change"] = "answer",
    known: dict[str, Any] | None = None,
    choice: str | None = None,
    lang: Literal["en", "hi", "mr"] = "en",
) -> GuideState:
    values: TurnInput = {
        "thread_id": THREAD,
        "student_id": STUDENT,
        "message_id": message_id,
        "lang": lang,
        "action": action,
        "message": message,
        "button": button,
        "choice": choice,
        "known": KNOWN if known is None else known,
    }
    return GuideState.model_validate(await graph.ainvoke(values, CONFIG))


def career_route(choice: str = "career") -> dict[str, Any]:
    return {"answers": {"route": {"type": "choice", "choice": choice, "confidence": 0.9}}}


def test_plan_my_path_needs_a_saved_profile() -> None:
    async def work() -> None:
        api = FakeApi()
        graph = build_graph(api, InMemorySaver(), ranked())
        state = await turn(graph, "message-0001", action="start", button="career", known={})
        assert (state.stage, state.reply, state.buttons) == ("choose", NEED_PROFILE, ["profile"])
        assert not api.model_calls

    asyncio.run(work())


def test_asks_only_what_is_missing_then_reads_it_back_and_suggests() -> None:
    async def work() -> None:
        api = FakeApi(
            [facts_out(school_stream="science_pcm", age=17, can_relocate="state", quote=FACTS_ANSWER), PICKS]
        )
        graph = build_graph(api, InMemorySaver(), ranked(), 4500)

        ask = await turn(graph, "message-0001", action="start", button="career")
        assert ask.stage == "career_questions" and ask.active_agent == "career"
        assert set(ask.career.asking) == {"school_stream", "age", "can_relocate"}
        assert "subjects" in ask.reply and "how old" in ask.reply and ask.reply.count("?") == 1
        assert not api.model_calls  # the question is fixed text; Know me already gave class and place

        back = await turn(graph, "message-0002", message=FACTS_ANSWER)
        assert back.stage == "career_readback" and not back.save_career_facts
        assert "Science with Maths" in back.reply and "17 years old" in back.reply
        assert "anywhere in your state" in back.reply and "class 12 in Satara, Maharashtra" in back.reply

        done = await turn(graph, "message-0003", action="agree")
        assert done.stage == "career_results" and done.active_agent is None
        assert done.save_career_facts and done.save_career_plan
        assert done.career.facts.model_dump() == {
            "school_stream": "science_pcm",
            "age": 17,
            "can_relocate": "state",
        }
        call = api.model_calls[-1]
        assert (call["schema"], call["role"], call["max_tokens"]) == ("CareerChooseOut", "career", 4500)
        assert "stream pcm" in call["context"]["situation"]

        cards = {c.career_id: c for c in done.career.cards}
        assert list(cards)[:2] == ["iti_electrician", "software_developer"]
        assert "not_a_real_career" not in cards
        assert cards["nurse"].route.id == "anm"  # B.Sc Nursing needs Biology; the rules' route is kept
        assert cards["software_developer"].route.id == "btech"  # allowed for Maths
        assert len(done.career.cards) <= 8
        assert sum(1 for c in done.career.cards if not c.stem) >= 2  # code added non-STEM paths
        assert any(c.added_by == "balance" for c in done.career.cards)

        electrician = cards["iti_electrician"]
        assert [w.quote for w in electrician.why] == [
            "fixed the school speaker",
            None,
        ]  # made-up quote dropped
        assert electrician.watch_outs and "₹" not in " ".join(electrician.watch_outs)
        assert "%" not in " ".join(electrician.watch_outs)
        assert electrician.first_steps == ["Earn as a helper", "Visit the ITI in Satara"]
        assert (electrician.route.cost_min, electrician.route.cost_max) == (2000, 40000)  # from the catalogue
        assert "5000" not in done.reply and done.reply.startswith("Electrician, software developer")
        assert any(r.career_id == "pharmacist" for r in done.career.ruled_out) is False  # PCM may do D.Pharm

    asyncio.run(work())


def test_a_named_goal_is_never_dropped() -> None:
    async def work() -> None:
        known = KNOWN | {
            "fields": FIELDS | {"goals": ["become a nurse"]},
            "facts": dict(STUDIES) | {"school_stream": "science_pcb", "age": 17, "can_relocate": "district"},
        }
        picks = {
            "picks": [pick("lab_technician", "dmlt"), pick("gda", "nsqf")],
            "summary": "Lab work fits you.",
        }
        api = FakeApi([picks])
        graph = build_graph(api, InMemorySaver(), ranked())
        state = await turn(graph, "message-0001", action="start", button="career", known=known)
        assert state.stage == "career_results"
        ids = [c.career_id for c in state.career.cards]
        assert "nurse" in ids[:3]
        nurse = next(c for c in state.career.cards if c.career_id == "nurse")
        assert (nurse.added_by, nurse.fit) == ("you_named_it", "good")
        assert len(api.model_calls) == 1  # nothing was missing, so no question

    asyncio.run(work())


def test_unclear_answer_is_re_asked_once_then_paths_are_suggested() -> None:
    async def work() -> None:
        api = FakeApi([facts_out(quote=None), facts_out(quote=None), PICKS])
        graph = build_graph(api, InMemorySaver(), ranked())
        await turn(graph, "message-0001", action="start", button="career")
        again = await turn(graph, "message-0002", message="hmm")
        assert again.stage == "career_questions" and again.reply.startswith("Let's try that once more.")
        results = await turn(graph, "message-0003", message="I don't know")
        assert results.stage == "career_results" and not results.save_career_facts
        assert set(results.career.asked) == {"school_stream", "age", "can_relocate"}
        assert any("check your Class 11-12 subjects" in w for c in results.career.cards for w in c.watch_outs)

        # A new "Plan my path" tap does not ask the same question again.
        api.outputs.append(PICKS)
        rerun = await turn(graph, "message-0004", action="start", button="career")
        assert rerun.stage == "career_results"

    asyncio.run(work())


def test_a_failed_decider_never_confirms_the_readback() -> None:
    async def work() -> None:
        api = FakeApi(
            [
                facts_out(age=17, quote="I am 17"),
                facts_out(age=17, quote="ok fine"),
            ],
            [{"answers": {}}, OpenRouterError("down")],
        )
        graph = build_graph(api, InMemorySaver(), ranked())
        await turn(graph, "message-0001", action="start", button="career")
        await turn(graph, "message-0002", message="I am 17")
        state = await turn(graph, "message-0003", message="ok fine")
        assert state.stage == "career_readback" and not state.save_career_facts
        assert state.decision is not None and state.decision.failed

    asyncio.run(work())


def test_a_rejected_path_is_left_out_of_the_next_suggestions() -> None:
    async def work() -> None:
        known = KNOWN | {
            "facts": dict(STUDIES) | {"school_stream": "science_pcm", "age": 17, "can_relocate": "state"}
        }
        reject = {"rejects": [{"career_id": "software_developer", "quote": "coding is not for me"}]}
        second = {
            "picks": [pick("iti_electrician", "iti"), pick("software_developer", "btech")],
            "summary": "x",
        }
        api = FakeApi([PICKS, reject, second], [career_route()])
        graph = build_graph(api, InMemorySaver(), ranked())
        first = await turn(graph, "message-0001", action="start", button="career", known=known)
        assert "software_developer" in first.career.career_ids
        state = await turn(graph, "message-0002", message="Thanks, but coding is not for me", known=known)
        assert state.stage == "career_results" and state.career.excluded == ["software_developer"]
        assert "software_developer" not in state.career.career_ids
        shortlist_ids = {line["id"] for line in api.model_calls[-1]["context"]["shortlist"]}
        assert "software_developer" not in shortlist_ids

    asyncio.run(work())


def test_saved_feedback_and_an_empty_catalogue() -> None:
    async def work() -> None:
        known = KNOWN | {
            "facts": dict(STUDIES) | {"school_stream": "science_pcm", "age": 17, "can_relocate": "state"},
            "excluded": ["iti_electrician"],
        }
        api = FakeApi([PICKS])
        state = await turn(
            build_graph(api, InMemorySaver(), ranked()),
            "message-0001",
            button="career",
            action="start",
            known=known,
        )
        assert "iti_electrician" not in state.career.career_ids

        empty = await turn(
            build_graph(FakeApi(), InMemorySaver(), RankedSearch([])),
            "message-0002",
            button="career",
            action="start",
            known=known,
        )
        assert empty.reply == NO_CATALOGUE
        unset = await turn(
            build_graph(FakeApi(), InMemorySaver()),
            "message-0003",
            button="career",
            action="start",
            known=known,
        )
        assert unset.reply == NO_CATALOGUE

    asyncio.run(work())


def test_money_is_removed_but_plain_numbers_stay() -> None:
    assert strip_money("Costs ₹40,000 and pays 15000 per month; 60% pass.") == "Costs and pays; pass."
    assert strip_money("After Class 12, in 6 months, at age 18") == "After Class 12, in 6 months, at age 18"


class SlowExplain(FakeApi):
    """Each card's explanation takes 0.2 s; one fails. Shows the calls really run at the same time."""

    def __init__(self, *args: Any, fail: str | None = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fail = fail
        self.running = 0
        self.most_at_once = 0

    async def structured(self, system: str, context: str, schema: Any, **kwargs: Any) -> Any:
        if schema.__name__ != "CareerExplainOut":
            return await super().structured(system, context, schema, **kwargs)
        self.running += 1
        self.most_at_once = max(self.most_at_once, self.running)
        try:
            await asyncio.sleep(0.2)
            if json.loads(context)["path"]["id"] == self.fail:
                raise OpenRouterError("timed out")
            return await super().structured(system, context, schema, **kwargs)
        finally:
            self.running -= 1


def test_cards_are_explained_at_the_same_time_and_one_failure_keeps_the_card() -> None:
    async def work() -> None:
        known = KNOWN | {
            "fields": FIELDS | {"goals": ["become a nurse"]},
            "facts": dict(STUDIES) | {"school_stream": "science_pcb", "age": 17, "can_relocate": "district"},
        }
        picks = {
            "picks": [
                pick("lab_technician", "dmlt"),  # not on this shortlist: ignored
                pick("gda", "nsqf"),
                pick("iti_electrician", "iti", headline="Wiring work in your district"),
            ],
            "summary": "Lab work fits you.",
        }
        api = SlowExplain([picks], fail="gda")
        api.explanations["nurse"] = {"why": [{"point": "You want to care for people.", "quote": None}]}
        # Vector search ranks lab technician last, so it is not on the shortlist.
        graph = build_graph(
            api, InMemorySaver(), ranked(first=["gda", "iti_electrician"], last=["lab_technician"])
        )
        start = time.perf_counter()
        state = await turn(graph, "message-0001", action="start", button="career", known=known)
        seconds = time.perf_counter() - start

        cards = {c.career_id: c for c in state.career.cards}
        assert len(api.explain_calls) == len(cards) - 1  # every card asked once; the failed one not recorded
        assert api.most_at_once == len(cards), "all explanations run together"
        assert seconds < 0.2 * len(cards) / 2, f"{seconds:.2f} s: explanations ran one after another"
        assert [c["schema"] for c in api.model_calls] == ["CareerChooseOut"]  # one choose call

        assert "lab_technician" not in cards
        assert cards["iti_electrician"].headline == "Wiring work in your district"
        assert cards["nurse"].added_by == "you_named_it"
        assert [w.point for w in cards["nurse"].why] == ["You want to care for people."], (
            "code-added cards are explained too"
        )
        assert cards["gda"].why == [] and cards["gda"].route.id, "a failed explanation keeps the checked card"
        for call in api.explain_calls:
            assert call["context"]["chosen_route"] and "shortlist" not in call["context"]

    asyncio.run(work())
