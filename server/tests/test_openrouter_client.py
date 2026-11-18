import asyncio
import json
from typing import Any

import httpx
import pytest

from kaabil.core.config import OpenRouterSettings, load_settings
from kaabil.integrations.agents.profile import ProfileTurnOut
from kaabil.integrations.graph.decider import ALWAYS_ASKED, INTERVIEW_KEYS, parse_decision, question_specs
from kaabil.integrations.openrouter import OpenRouterClient, OpenRouterError, OpenRouterRefusal
from tests.agent_fakes import STORY, story_answers


def client(handler: Any, *, max_retries: int = 0) -> OpenRouterClient:
    return OpenRouterClient(
        "test-key-that-must-not-leak",
        decider_model="perplexity/pplx-decider-flash-v1.2",
        profile_model="primary",
        fallback_model="fallback",
        max_retries=max_retries,
        transport=httpx.MockTransport(handler),
    )


def test_decisions_use_the_dedicated_endpoint_and_typed_questions() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.url.path == "/api/alpha/decisions"
        assert body["model"] == "perplexity/pplx-decider-flash-v1.2"
        assert body["questions"]["route"]["type"] == "choice"
        assert body["questions"]["distress"]["type"] == "noul"
        assert set(body["questions"]["route"]["criteria"]) == {"profile", "career", "eligibility", "other"}
        return httpx.Response(200, json={"answers": {"distress": {"type": "noul", "noul": 0.1}}})

    async def work() -> None:
        api = client(respond)
        try:
            decision = parse_decision(await api.decide(STORY, question_specs(ALWAYS_ASKED)), ALWAYS_ASKED)
            assert decision.distress == 0.1 and decision.route is None
        finally:
            await api.aclose()

    asyncio.run(work())


def test_completion_sends_a_strict_schema_and_falls_back_on_invalid_output() -> None:
    models: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.url.path == "/api/v1/chat/completions"
        models.append(body["model"])
        contract = body["response_format"]["json_schema"]
        assert contract["strict"] is True
        for node in [contract["schema"], *contract["schema"]["$defs"].values()]:
            if "properties" in node:
                assert node["additionalProperties"] is False
                assert set(node["required"]) == set(node["properties"])
        content = "invalid json" if body["model"] == "primary" else json.dumps(story_answers()[0])
        return httpx.Response(
            200, json={"choices": [{"message": {"content": content}, "finish_reason": "stop"}]}
        )

    async def work() -> None:
        api = client(respond)
        try:
            answer = await api.structured("Profile task", STORY, ProfileTurnOut)
            assert answer.extracted.skills == ["phone repair"]
            assert models == ["primary", "fallback"]
        finally:
            await api.aclose()

    asyncio.run(work())


@pytest.mark.parametrize("status", [401, 402, 403])
def test_auth_and_credit_errors_are_not_retried_or_exposed(status: int) -> None:
    calls = 0

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(status, json={"error": "test-key-that-must-not-leak and student data"})

    async def work() -> None:
        api = client(respond, max_retries=2)
        try:
            with pytest.raises(OpenRouterError) as caught:
                await api.structured("Task", "Student", ProfileTurnOut)
            assert caught.value.status == status and "must-not-leak" not in str(caught.value)
            assert calls == 1
        finally:
            await api.aclose()

    asyncio.run(work())


@pytest.mark.parametrize("model", ["nvidia/nemotron-3.5-super-vl", "qwen/qwen3-30b-a3b-instruct-2507"])
def test_optional_reasoning_does_not_exhaust_nemotron_or_filter_out_qwen(model: str) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if model == "nvidia/nemotron-3.5-super-vl":
            assert body["reasoning"] == {"enabled": False}
        else:
            assert "reasoning" not in body
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(story_answers()[0])}, "finish_reason": "stop"}]
            },
        )

    async def work() -> None:
        api = OpenRouterClient(
            "test-key-that-must-not-leak",
            decider_model="test-decider",
            profile_model=model,
            transport=httpx.MockTransport(respond),
        )
        try:
            result = await api.structured("Profile task", STORY, ProfileTurnOut)
            assert result.extracted.skills == ["phone repair"]
        finally:
            await api.aclose()

    asyncio.run(work())


def test_refusal_does_not_switch_models() -> None:
    calls = 0

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"choices": [{"message": {"refusal": "declined", "content": None}}]})

    async def work() -> None:
        api = client(respond)
        try:
            with pytest.raises(OpenRouterRefusal):
                await api.structured("Task", "Student", ProfileTurnOut)
            assert calls == 1
        finally:
            await api.aclose()

    asyncio.run(work())


def test_rate_limit_retry_is_bounded() -> None:
    calls = 0

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429, json={"error": "limited"})

    async def work() -> None:
        api = client(respond, max_retries=1)
        try:
            with pytest.raises(OpenRouterError):
                await api.decide("State", question_specs(ALWAYS_ASKED))
            assert calls == 2
        finally:
            await api.aclose()

    asyncio.run(work())


@pytest.mark.parametrize("value", [True, "0.9", -0.1, 1.1, float("nan"), None])
def test_malformed_decisions_never_become_safe_or_negative_answers(value: Any) -> None:
    decision = parse_decision(
        {"answers": {"distress": {"type": "noul", "noul": value}, "route": {"type": "refusal"}}}, ALWAYS_ASKED
    )
    assert decision.distress is None and decision.route is None


def test_partial_valid_decisions_survive_refusals_and_bad_routes() -> None:
    decision = parse_decision(
        {
            "answers": {
                "distress": {"type": "refusal"},
                "route": {"type": "choice", "choice": ["profile"], "confidence": 0.99},
                "has_skills": {"type": "noul", "noul": 0.8},
            }
        },
        ALWAYS_ASKED + INTERVIEW_KEYS,
    )
    assert decision.distress is None and decision.route is None and decision.has_skills == 0.8


def test_settings_accept_model_overrides_and_keep_secrets_out_of_repr() -> None:
    settings = load_settings(
        {
            "OPENROUTER_API_KEY": "private-test-key",
            "OPENROUTER_DECIDER_MODEL": "perplexity/pplx-decider-v1.3:free",
            "OPENROUTER_PROFILE_MODEL": "some/open-model",
            "OPENROUTER_FALLBACK_MODEL": "",
            "GRAPH_CHECKPOINTER": "memory",
        }
    )
    assert (
        settings.openrouter.profile_model == "some/open-model" and settings.openrouter.fallback_model is None
    )
    assert settings.graph_checkpointer == "memory" and "private-test-key" not in repr(settings)
    assert not OpenRouterSettings().configured


def test_production_refuses_memory_checkpoints() -> None:
    with pytest.raises(RuntimeError, match="GRAPH_CHECKPOINTER"):
        load_settings({"ENV": "prod", "GRAPH_CHECKPOINTER": "memory"})
