"""Guide -> Profile / Career / clarification / teacher alert / unavailable workflow -> END.

Run once per message with the same checkpointer/thread_id. Checkpoints contain plain JSON values,
not live model clients or database objects. Database writes happen in the service AFTER the graph.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Literal

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from kaabil.integrations.agents.career_runtime import CareerAgent
from kaabil.integrations.agents.profile_runtime import ProfileAgent
from kaabil.integrations.graph.decider import (
    ALWAYS_ASKED,
    DISTRESS_THRESHOLD,
    INTERVIEW_KEYS,
    READBACK_KEYS,
    ROUTE_THRESHOLD,
    Decision,
    parse_decision,
    question_specs,
)
from kaabil.integrations.graph.state import GuideState, TurnInput
from kaabil.integrations.openrouter import AgentApi, OpenRouterError
from kaabil.shared.careers import CareerEntry

logger = logging.getLogger(__name__)
ProfileGraph = CompiledStateGraph[GuideState, None, TurnInput, GuideState]


def route(state: GuideState) -> Literal["profile", "career", "alert", "choose", "unavailable"]:
    decision = state.decision
    if decision is not None and decision.distress is not None and decision.distress > DISTRESS_THRESHOLD:
        return "alert"
    workflow = state.active_agent or state.button
    if (
        workflow is None
        and decision is not None
        and decision.route is not None
        and decision.route.probability > ROUTE_THRESHOLD
        and decision.route.choice != "other"
    ):
        workflow = decision.route.choice
    if workflow == "profile":
        return "profile"
    if workflow == "career":
        return "career"
    return "unavailable" if workflow is not None else "choose"


def build_graph(
    api: AgentApi,
    checkpointer: BaseCheckpointSaver[Any],
    catalogue: list[CareerEntry] | None = None,
    career_max_tokens: int = 4500,
) -> ProfileGraph:
    async def guide(state: GuideState) -> dict[str, Any]:
        decision = Decision()
        if state.message.strip():
            keys = ALWAYS_ASKED
            if state.active_agent == "profile" or state.button == "profile":
                keys += READBACK_KEYS if state.profile.stage == "readback" else INTERVIEW_KEYS
            elif (state.active_agent == "career" or state.button == "career") and (
                state.career.stage == "readback"
            ):
                keys += READBACK_KEYS
            context = json.dumps(
                {
                    "student_message": state.message,
                    "active_workflow": state.active_agent,
                    "stage": state.career.stage if state.active_agent == "career" else state.profile.stage,
                    "last_question": state.career.last_question
                    if state.active_agent == "career"
                    else state.profile.last_question,
                    "profile": state.profile.fields.model_dump(),
                }
            )
            try:
                decision = parse_decision(await api.decide(context, question_specs(keys)), keys)
            except OpenRouterError as exc:
                logger.warning("Decider unavailable: status=%s", exc.status)
                decision = Decision(failed=True)
        return {
            "decision": decision.model_dump(mode="json"),
            "reply": "",
            "alert_teacher": False,
            "save_profile": False,
            "save_career_facts": False,
            "save_career_plan": False,
            "buttons": [],
        }

    def clarify(state: GuideState) -> dict[str, Any]:
        return {
            "active_agent": None,
            "stage": "choose",
            "reply": "Would you like to build your profile, explore careers, or check scholarships?",
            "buttons": ["profile", "career", "eligibility"],
        }

    def unavailable(state: GuideState) -> dict[str, Any]:
        return {
            "active_agent": None,
            "stage": "choose",
            "reply": "The scholarship check is being built. "
            "You can build your profile or plan your path now.",
            "buttons": ["profile", "career"],
        }

    def alert(state: GuideState) -> dict[str, Any]:
        return {
            "active_agent": None,
            "stage": "alert",
            "alert_teacher": True,
            "reply": "Thank you for telling me. Please speak to your teacher or a trusted adult now.",
        }

    builder = StateGraph(GuideState, input_schema=TurnInput)
    builder.add_node("guide", guide)
    builder.add_node("profile", ProfileAgent(api).turn)
    builder.add_node("career", CareerAgent(api, catalogue or [], career_max_tokens).turn)
    builder.add_node("choose", clarify)
    builder.add_node("unavailable", unavailable)
    builder.add_node("alert", alert)
    builder.add_edge(START, "guide")
    builder.add_conditional_edges("guide", route)
    for node in ("profile", "career", "choose", "unavailable", "alert"):
        builder.add_edge(node, END)
    return builder.compile(checkpointer=checkpointer, name="kaabil-guide-profile")
