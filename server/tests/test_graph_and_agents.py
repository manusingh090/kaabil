import typing

import pytest
from pydantic import ValidationError

from kaabil.integrations.agents.eligibility import FactReadOut, SchemeJudgementOut
from kaabil.integrations.agents.profile import ProfileTurnOut
from kaabil.integrations.graph.decider import QUESTIONS, Decision, DecisionKey
from kaabil.integrations.graph.state import MAX_QUESTIONS, GuideState

OID = "665f1c2ab3e4d5f6a7b8c9d0"


def test_every_decider_key_has_a_question_and_a_field() -> None:
    keys = set(typing.get_args(DecisionKey))
    assert set(QUESTIONS) == keys
    assert keys <= set(Decision.model_fields)


def test_failed_decider_means_not_answered() -> None:
    decision = Decision(failed=True)
    assert decision.distress is None
    assert decision.route is None


def test_state_survives_the_checkpointer_round_trip() -> None:
    """Rahul, turn 1 of docs/PROFILE_FLOW.md section 7."""
    state = GuideState.model_validate(
        {
            "thread_id": OID,
            "student_id": OID,
            "message_id": "2f1c9a7e-0b5d-4c41-9a63-1f2e3d4c5b6a",
            "lang": "hi",
            "message": "I help my father in the field, then fix phones for people",
            "active_agent": "profile",
            "stage": "interview",
            "decision": {"distress": 0.02, "clear_answer": 0.91, "has_skills": 0.88},
            "profile": {
                "fields": {"daily_life": "Helps his father in the field", "skills": ["phone repair"]},
                "covered": ["daily_life", "skills", "interests"],
                "asked": 1,
                "last_question": "What do you do on a normal day?",
            },
        }
    )
    again = GuideState.model_validate_json(state.model_dump_json())
    assert again == state


def test_interview_stops_at_five_questions() -> None:
    with pytest.raises(ValidationError):
        GuideState.model_validate(
            {
                "thread_id": OID,
                "student_id": OID,
                "message_id": "msg-00000001",
                "lang": "mr",
                "profile": {"asked": MAX_QUESTIONS + 1},
            }
        )


def test_profile_output_rejects_unknown_fields() -> None:
    reply = {
        "extracted": {"goals": ["work with computers"]},
        "say": "Tell me about something you did that made you proud",
        "asks_about": "proud_moment",
    }
    ProfileTurnOut.model_validate(reply)
    with pytest.raises(ValidationError):
        ProfileTurnOut.model_validate({**reply, "extracted": {"caste": "x"}})


def test_eligibility_output_has_no_room_for_amounts() -> None:
    judgement = {
        "scheme_id": "central_sector_scholarship",
        "criteria": [
            {
                "criterion_id": "marks",
                "criterion": "Above the 80th percentile in the Class 12 board",
                "verdict": "met",
                "clause_id": "2.1",
                "quote": "above 80th percentile of successful candidates",
                "reason": "Rahul is at the 85th percentile",
                "facts_used": ["class12_percentile"],
            }
        ],
    }
    SchemeJudgementOut.model_validate(judgement)
    with pytest.raises(ValidationError):
        SchemeJudgementOut.model_validate({**judgement, "amount": 12000})


def test_spoken_numbers_become_numbers() -> None:
    fact = FactReadOut.model_validate(
        {"key": "family_income_inr_year", "value": 300000, "said_as": "teen lakh"}
    )
    assert fact.value == 300000
