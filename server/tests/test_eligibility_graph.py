"""Find money through the real graph with scripted model answers (no API credits)."""

from __future__ import annotations

import asyncio
from datetime import date
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver

from kaabil.integrations.agents.eligibility_runtime import (
    CONSENT_TEXT,
    NEED_PROFILE,
    QUESTION,
    inr,
    plain_number,
)
from kaabil.integrations.graph.runtime import build_graph
from kaabil.integrations.openrouter import OpenRouterError
from scripts.seed_schemes import read_schemes
from tests.agent_fakes import FakeApi
from tests.test_career_graph import turn

SCHEMES = read_schemes().schemes  # file order: CSSS, Rajarshi Shahu, Pragati degree, Pragati diploma
CLAUSE = {s.id: {c.clause_id: c.text for c in s.clauses} for s in SCHEMES}

STUDIES = {
    "course_level": "ug",
    "course_name": "B.Com",
    "year_of_study": 2,
    "district": "Satara",
    "state": "Maharashtra",
}
KNOWN: dict[str, Any] = {
    "profile_saved": True,
    "fields": {"skills": ["keeping shop accounts"]},
    "studies": STUDIES,
    "facts": dict(STUDIES),
    "excluded": [],
}
RAHUL_SAYS = (
    "I study by distance learning in a government college, my percentile is 85, "
    "I get no other scholarship, family income is three lakh and I am a boy"
)


def facts(**values: Any) -> dict[str, Any]:
    base = {
        k: None
        for k in (
            "study_mode",
            "institution_type",
            "class12_percentile",
            "last_exam_percent",
            "holds_other_scholarship",
            "family_income_inr_year",
            "gender",
            "quote",
        )
    }
    return base | values


def judged(scheme_id: str, verdicts: dict[str, str], quotes: dict[str, str] | None = None) -> dict[str, Any]:
    """The AI's answer for one scheme: each criterion quoting the start of its own clause."""
    scheme = next(s for s in SCHEMES if s.id == scheme_id)
    out = []
    for c in scheme.criteria:
        if c.id not in verdicts:
            continue
        quote = (quotes or {}).get(c.id, CLAUSE[scheme_id][c.clause_id][:40])
        out.append(
            {
                "criterion_id": c.id,
                "verdict": verdicts[c.id],
                "clause_id": c.clause_id,
                "quote": quote,
                "reason": f"About {c.id}; it pays ₹12,000 a year.",
            }
        )
    return {"criteria": out}


def graph_for(api: FakeApi) -> Any:
    return build_graph(api, InMemorySaver(), [], schemes=SCHEMES)


def test_find_money_needs_a_saved_profile() -> None:
    async def work() -> None:
        api = FakeApi()
        state = await turn(graph_for(api), "message-0001", action="start", button="eligibility", known={})
        assert (state.stage, state.reply, state.buttons) == ("choose", NEED_PROFILE, ["profile"])
        assert not api.model_calls

    asyncio.run(work())


def test_rahul_the_regular_course_rule_vetoes_without_any_model_call() -> None:
    """docs/KAABIL.md demo: B.Com year 2 by distance, 85th percentile, income 3 lakh."""

    async def work() -> None:
        api = FakeApi(
            [
                facts(
                    study_mode="distance",
                    institution_type="government",
                    class12_percentile=85,
                    holds_other_scholarship=False,
                    family_income_inr_year=300000,
                    gender="male",
                    quote=RAHUL_SAYS,
                )
            ]
        )
        graph = graph_for(api)
        consent = await turn(graph, "message-0001", action="start", button="eligibility", known=KNOWN)
        assert (consent.stage, consent.reply) == ("eligibility_consent", CONSENT_TEXT)

        ask = await turn(graph, "message-0002", action="agree", known=KNOWN)
        assert ask.stage == "eligibility_questions" and ask.save_sensitive_consent
        assert ask.reply == QUESTION["study_mode"], "one short question at a time"
        assert [c.id for c in ask.choices] == ["regular", "distance", "skip"]

        back = await turn(graph, "message-0003", message=RAHUL_SAYS, known=KNOWN)
        assert back.stage == "eligibility_readback" and not back.save_eligibility_facts, (
            "everything was said in one answer: no more questions"
        )
        assert "₹3,00,000 a year" in back.reply and "distance learning" in back.reply

        done = await turn(graph, "message-0004", action="agree", known=KNOWN)
        assert (
            done.stage == "eligibility_results"
            and done.save_eligibility_facts
            and done.save_eligibility_check
        )
        assert all(f.confirmed for f in done.eligibility.pending_facts)
        results = {r.scheme_id: r for r in done.eligibility.results}
        csss = results["pm_usp_csss"]
        assert csss.status == "not_eligible" and csss.amounts[0].rupees == 12000
        regular = next(c for c in csss.criteria if c.criterion_id == "regular_course")
        assert (regular.rule_verdict, regular.final) == ("not_met", "not_met")
        assert "not correspondence or distance mode" in regular.clause.text
        assert results["aicte_pragati_degree"].status == "not_eligible"  # girls only
        assert "4 scholarships are not open to you now." in done.reply, (
            "the chat says little; the screen explains"
        )
        assert "will get" not in done.reply.lower()
        assert len(api.model_calls) == 1, "every scheme was ruled out by a rule: no judging calls"

    asyncio.run(work())


def test_the_ai_judges_from_quoted_clauses_and_a_disagreement_goes_to_the_teacher() -> None:
    async def work() -> None:
        says = "regular government college, percentile 92, no scholarship, income 2 lakh, I am a girl"
        known = KNOWN | {"sensitive_consent": True}
        api = FakeApi(
            [
                facts(
                    study_mode="regular",
                    institution_type="government",
                    class12_percentile=92,
                    holds_other_scholarship=False,
                    family_income_inr_year=200000,
                    gender="female",
                    quote=says,
                ),
                # CSSS: the college criterion quotes words that are not in its clause -> not used
                judged(
                    "pm_usp_csss",
                    {
                        "class12_top_20": "met",
                        "degree_course": "met",
                        "regular_course": "met",
                        "recognised_college": "met",
                        "no_other_scholarship": "met",
                        "income_limit": "met",
                    },
                    quotes={"recognised_college": "any college is fine"},
                ),
                judged(
                    "mh_rajarshi_shahu_fee",
                    {
                        "maharashtra_domicile": "met",
                        "income_limit": "met",
                        "general_or_sebc": "met",
                        "regular_course": "met",
                        "no_other_scholarship": "met",
                        "government_or_aided_college": "met",
                    },
                ),
                # Pragati: the rule says ug is fine, the AI reads B.Com as not a technical degree
                judged(
                    "aicte_pragati_degree",
                    {
                        "girl_student": "met",
                        "technical_degree_year1": "not_met",
                        "income_limit": "met",
                        "no_other_scholarship": "met",
                    },
                ),
            ]
        )
        graph = graph_for(api)
        ask = await turn(graph, "message-0001", action="start", button="eligibility", known=known)
        assert ask.stage == "eligibility_questions", "consent given earlier is not asked again"
        await turn(graph, "message-0002", message=says, known=known)
        done = await turn(graph, "message-0003", action="agree", known=known)
        results = {r.scheme_id: r for r in done.eligibility.results}

        assert results["mh_rajarshi_shahu_fee"].status == "eligible"
        assert results["mh_rajarshi_shahu_fee"].benefit.startswith("Tuition and exam fees")
        csss = results["pm_usp_csss"]
        college = next(c for c in csss.criteria if c.criterion_id == "recognised_college")
        assert (college.ai_verdict, college.final) == ("not_sure", "not_sure"), (
            "unquoted verdicts don't count"
        )
        assert csss.status == "not_sure"
        pragati = results["aicte_pragati_degree"]
        assert pragati.status == "not_sure" and pragati.needs_teacher_check
        assert results["aicte_pragati_diploma"].status == "not_eligible"
        assert next(r.status for r in done.eligibility.results) == "eligible", "eligible schemes come first"
        reasons = " ".join(c.reason for r in done.eligibility.results for c in r.criteria)
        assert "12,000" not in reasons, "money the AI writes into a reason is removed"
        assert "Ask your teacher to check AICTE Pragati (degree)" in done.reply
        judged_schemes = [
            c["context"]["scheme"] for c in api.model_calls if c["schema"] == "SchemeJudgementOut"
        ]
        assert len(judged_schemes) == 3, "the diploma scheme was ruled out by the course rule, not judged"

    asyncio.run(work())


def test_declining_consent_asks_nothing_private_and_leaves_those_rules_not_sure() -> None:
    async def work() -> None:
        says = "regular course in an aided college, percentile 90, no other scholarship"
        api = FakeApi(
            [
                facts(
                    study_mode="regular",
                    institution_type="aided",
                    class12_percentile=90,
                    holds_other_scholarship=False,
                    family_income_inr_year=100000,
                    quote=says,
                ),
                OpenRouterError("down"),
                OpenRouterError("down"),
                OpenRouterError("down"),
            ]
        )
        graph = graph_for(api)
        await turn(graph, "message-0001", action="start", button="eligibility", known=KNOWN)
        ask = await turn(graph, "message-0002", action="change", known=KNOWN)
        assert ask.stage == "eligibility_questions" and not ask.save_sensitive_consent
        assert "income" not in ask.reply and "girl" not in ask.reply
        back = await turn(graph, "message-0003", message=says, known=KNOWN)
        assert "income" not in back.reply, "a volunteered income is not kept without consent"
        done = await turn(graph, "message-0004", action="agree", known=KNOWN)
        results = {r.scheme_id: r for r in done.eligibility.results}
        income = next(c for c in results["pm_usp_csss"].criteria if c.criterion_id == "income_limit")
        assert (income.rule_verdict, income.final) == ("not_sure", "not_sure")
        assert results["pm_usp_csss"].status == "not_sure", "a skipped fact is never a no"
        # The judging model was down: the hard rules still decided what they could.
        regular = next(c for c in results["pm_usp_csss"].criteria if c.criterion_id == "regular_course")
        assert regular.final == "met"

    asyncio.run(work())


def test_unclear_answer_is_asked_once_more_then_the_next_question() -> None:
    async def work() -> None:
        api = FakeApi([facts(), facts()])
        graph = graph_for(api)
        known = KNOWN | {"sensitive_consent": True}
        await turn(graph, "message-0001", action="start", button="eligibility", known=known)
        again = await turn(graph, "message-0002", message="hmm", known=known)
        assert again.reply == "Let's try that once more. " + QUESTION["study_mode"]
        assert [c.id for c in again.choices] == ["regular", "distance", "skip"]
        nxt = await turn(graph, "message-0003", message="I don't know", known=known)
        assert (nxt.stage, nxt.reply) == ("eligibility_questions", QUESTION["institution_type"])

    asyncio.run(work())


def test_tapped_answers_need_no_model_call_until_judging() -> None:
    """Rahul by taps: each answer is one tap (or a plain number), read by code."""

    async def work() -> None:
        api = FakeApi([OpenRouterError("down")] * 4)
        graph = graph_for(api)
        known = KNOWN | {"sensitive_consent": True}
        ask = await turn(graph, "message-0001", action="start", button="eligibility", known=known, lang="hi")
        assert [c.label for c in ask.choices] == ["नियमित कॉलेज", "दूरस्थ या ओपन", "छोड़ें"]
        seen = [ask.eligibility.asking[0]]
        answers = {
            "study_mode": {"choice": "regular"},
            "institution_type": {"choice": "government"},
            "class12_percentile": {"choice": "skip"},
            "holds_other_scholarship": {"choice": "no"},
            "family_income_inr_year": {"message": "3,00,000"},
            "gender": {"choice": "male"},
        }
        state = ask
        for n in range(2, 12):
            if state.stage != "eligibility_questions":
                break
            key = state.eligibility.asking[0]
            stale = await turn(
                graph, f"message-{n:04d}", choice="female" if key != "gender" else "yes", known=known
            )
            assert stale.eligibility.asking == [key], "a tap that does not fit the question asks it again"
            state = await turn(graph, f"message-{n:04d}x", known=known, **answers[key])  # type: ignore[arg-type]
            if state.stage == "eligibility_questions":
                seen.append(state.eligibility.asking[0])
        assert state.stage == "eligibility_readback"
        assert seen == [
            "study_mode",
            "institution_type",
            "class12_percentile",
            "holds_other_scholarship",
            "family_income_inr_year",
            "gender",
        ]
        assert "₹3,00,000 a year" in state.reply and "Class 12" not in state.reply, "a skip is not a fact"
        assert not [c for c in api.model_calls if c["schema"] == "MoneyFactsOut"], "no AI call to read taps"

        again = await turn(graph, "message-0090", action="change", known=known)
        assert (again.stage, again.reply) == ("eligibility_questions", QUESTION["study_mode"]), (
            "Change starts the questions again"
        )

    asyncio.run(work())


def test_plain_numbers_are_read_by_code() -> None:
    assert plain_number("class12_percentile", "85") == 85
    assert plain_number("class12_percentile", "92.5 percentile") == 92.5
    assert plain_number("family_income_inr_year", "₹3,00,000") == 300000
    assert plain_number("family_income_inr_year", "250000 rupees") == 250000
    assert plain_number("family_income_inr_year", "3") is None, "3 could mean 3 lakh: the AI reads it"
    assert plain_number("family_income_inr_year", "three lakh") is None
    assert plain_number("class12_percentile", "85%") is None, "a percentage is not a percentile"
    assert plain_number("class12_percentile", "120") is None


def test_a_passed_deadline_is_said_with_the_next_round() -> None:
    async def work() -> None:
        from kaabil.integrations.agents.eligibility_runtime import EligibilityAgent
        from kaabil.integrations.graph.state import GuideState

        known = KNOWN | {
            "sensitive_consent": True,
            "facts": dict(STUDIES)
            | {
                "study_mode": "regular",
                "institution_type": "government",
                "class12_percentile": 90.0,
                "holds_other_scholarship": False,
                "family_income_inr_year": 200000,
                "gender": "male",
            },
        }
        api = FakeApi(
            [
                judged("pm_usp_csss", {c.id: "met" for c in SCHEMES[0].criteria}),
                judged("mh_rajarshi_shahu_fee", {c.id: "met" for c in SCHEMES[1].criteria}),
            ]
        )
        agent = EligibilityAgent(api, SCHEMES, today=lambda: date(2026, 12, 15))
        state = GuideState.model_validate(
            {
                "thread_id": "665f1c2ab3e4d5f6a7b8c9d0",
                "student_id": "665f1c2ab3e4d5f6a7b8c9d1",
                "message_id": "message-0001",
                "lang": "en",
                "action": "start",
                "button": "eligibility",
                "known": known,
            }
        )
        out = await agent.turn(state)
        assert out["stage"] == "eligibility_results"
        csss = next(r for r in out["eligibility"]["results"] if r["scheme_id"] == "pm_usp_csss")
        assert csss["status"] == "eligible" and csss["deadline_passed"]
        assert "Central Sector Scholarship deadline has passed" in out["reply"] and "June" in out["reply"]

    asyncio.run(work())


def test_rupees_read_back_the_indian_way() -> None:
    assert (inr(300000), inr(250000), inr(12000), inr(450), inr(12345678)) == (
        "₹3,00,000",
        "₹2,50,000",
        "₹12,000",
        "₹450",
        "₹1,23,45,678",
    )


def test_money_in_a_model_reason_is_caught_but_marks_are_not() -> None:
    from kaabil.integrations.agents.eligibility_runtime import RUPEES

    for money in ("below ₹4.5 lakh", "income of 3 lakh", "it pays Rs 12000", "20 thousand a month"):
        assert RUPEES.search(money), money
    for fine in ("You scored 91 percentile", "you got 85% marks", "Class 12 in 2024", "first year"):
        assert not RUPEES.search(fine), fine
