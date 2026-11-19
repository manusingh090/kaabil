"""Explicit model responses for exercising real graph transitions without API credits."""

import json
from collections import deque
from collections.abc import Sequence
from typing import Any

from kaabil.integrations.openrouter import DEFAULT_MAX_TOKENS, AgentRole, OpenRouterError
from kaabil.shared.common import Model
from kaabil.shared.domain import ProfileField

STORY = "I help my father on the farm, repair phones, and enjoy electronics."
GOAL = "I want to work with computers."
PROUD = "I fixed the school speaker before a function."


def answer(
    fields: dict[str, Any],
    quote: str,
    next_field: ProfileField | None = None,
    say: str = "What do you enjoy doing?",
) -> dict[str, Any]:
    return {
        "extracted": fields,
        "evidence": [{"field": key, "quote": quote, "is_correction": False} for key in fields],
        "asks_about": next_field,
        "say": say,
    }


def story_answers() -> list[dict[str, Any]]:
    return [
        answer(
            {"daily_life": "Helps on the farm", "skills": ["phone repair"], "interests": ["electronics"]},
            STORY,
            "goals",
            "What would you like to do in the future?",
        ),
        answer(
            {"goals": ["work with computers"]},
            GOAL,
            "proud_moment",
            "What have you done that made you proud?",
        ),
        answer({"proud_moment": "Fixed the school speaker"}, PROUD),
    ]


class FakeApi:
    def __init__(
        self,
        outputs: Sequence[dict[str, Any] | OpenRouterError] | None = None,
        decisions: Sequence[dict[str, Any] | OpenRouterError] | None = None,
    ) -> None:
        self.outputs = deque(outputs or [])
        self.decisions = deque(decisions or [])
        self.decision_calls: list[dict[str, Any]] = []
        self.model_calls: list[dict[str, Any]] = []
        # Plan my path: a scripted plan is written as one answer with each pick's explanation inside
        # (easier to read). The choose call returns the picks; each card's explain call, made at the
        # same time as the others, gets its pick's explanation by career id, or an empty one.
        self.explanations: dict[str, dict[str, Any]] = {}
        self.explain_calls: list[dict[str, Any]] = []

    async def decide(self, state: str, questions: dict[str, dict[str, Any]]) -> dict[str, Any]:
        self.decision_calls.append({"state": json.loads(state), "questions": questions})
        if self.decisions:
            response = self.decisions.popleft()
            if isinstance(response, OpenRouterError):
                raise response
            return response
        return {
            "answers": {
                key: {
                    "type": "choice",
                    "choice": "profile",
                    "probabilities": {"profile": 0.95, "career": 0.02, "eligibility": 0.02, "other": 0.01},
                }
                if key == "route"
                else {"type": "noul", "noul": 0.02 if key in {"distress", "agrees"} else 0.9}
                for key in questions
            }
        }

    async def structured[T: Model](
        self,
        system: str,
        context: str,
        schema: type[T],
        *,
        role: AgentRole = "profile",
        max_tokens: int = DEFAULT_MAX_TOKENS,
    ) -> T:
        if schema.__name__ == "CareerExplainOut":
            ctx = json.loads(context)
            self.explain_calls.append(
                {"context": ctx, "system": system, "role": role, "max_tokens": max_tokens}
            )
            empty: dict[str, Any] = {"why": [], "watch_out": None, "first_steps": [], "headline": None}
            return schema.model_validate(self.explanations.get(ctx["path"]["id"], empty))
        self.model_calls.append(
            {
                "schema": schema.__name__,
                "context": json.loads(context),
                "system": system,
                "role": role,
                "max_tokens": max_tokens,
            }
        )
        if not self.outputs:
            raise AssertionError(f"Unexpected {schema.__name__} model call")
        response = self.outputs.popleft()
        if isinstance(response, OpenRouterError):
            raise response
        if schema.__name__ == "CareerChooseOut":
            keep = {"career_id", "route_id", "fit"}
            for p in response.get("picks", []):
                self.explanations[p["career_id"]] = {k: v for k, v in p.items() if k not in keep}
            response = response | {"picks": [{k: p[k] for k in keep} for p in response.get("picks", [])]}
        return schema.model_validate(response)

    async def aclose(self) -> None:
        pass
