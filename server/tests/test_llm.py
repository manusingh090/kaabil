"""Agent model settings and the OpenRouter client, without network calls."""

from __future__ import annotations

from uuid import uuid4

import pytest
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult
from langchain_core.runnables import RunnableWithFallbacks
from langchain_openai import ChatOpenAI

from kaabil.core.config import AGENT_ROLES, DEFAULT_LLM, load_settings
from kaabil.integrations import llm
from kaabil.integrations.agents.profile import ProfileTurnOut
from kaabil.services.agent_models import AgentModels


def test_every_role_uses_the_default_unless_set() -> None:
    s = load_settings({"KAABIL_LLM_CAREER": "anthropic/claude-haiku-5.5"}).llm
    assert s.model_for("career") == "anthropic/claude-haiku-5.5"
    assert all(s.model_for(r) == DEFAULT_LLM for r in AGENT_ROLES if r != "career")
    s2 = load_settings({"KAABIL_LLM_DEFAULT": "qwen/qwen3.8-flash"}).llm
    assert s2.model_for("guide") == "qwen/qwen3.8-flash"


def test_fallbacks_and_reasoning_per_role() -> None:
    s = load_settings(
        {
            "KAABIL_LLM_PROFILE_FALLBACK": "a/one, b/two,",
            "KAABIL_LLM_PROFILE_REASONING": "low",
            "OPENROUTER_REASONING": "off",
        }
    ).llm
    assert s.fallbacks_for("profile") == ("a/one", "b/two")
    assert s.fallbacks_for("career") == ()
    assert s.reasoning_for("profile") == "low"
    assert s.reasoning_for("career") == "off"


def test_key_is_not_in_repr() -> None:
    s = load_settings({"OPENROUTER_API_KEY": "sk-or-secret"}).llm
    assert s.configured
    assert "sk-or-secret" not in repr(s)


def test_extra_body_privacy_and_reasoning() -> None:
    paid = llm.extra_body("anthropic/claude-haiku-5.5", "off")
    assert paid["provider"] == {"data_collection": "deny"}
    assert paid["reasoning"] == {"enabled": False}
    assert paid["usage"] == {"include": True}
    free = llm.extra_body("nvidia/nemotron-3.5-super-vl:free", "low")
    assert "provider" not in free  # OpenRouter answers 404 for :free models with the filter
    assert free["reasoning"] == {"effort": "low", "exclude": True}


def test_chat_model_points_at_openrouter() -> None:
    m = llm.chat_model("qwen/qwen3.8-flash", api_key="k")
    assert isinstance(m, ChatOpenAI)
    assert m.openai_api_base == llm.OPENROUTER_URL
    assert m.model_name == "qwen/qwen3.8-flash"


def test_missing_key_fails_clearly() -> None:
    with pytest.raises(llm.LLMNotConfigured):
        llm.chat_model("x/y", api_key=None)


def test_structured_with_fallbacks() -> None:
    r = llm.structured(ProfileTurnOut, "a/one", ("b/two",), api_key="k")
    assert isinstance(r, RunnableWithFallbacks)
    assert len(r.fallbacks) == 1
    assert not isinstance(llm.structured(ProfileTurnOut, "a/one", api_key="k"), RunnableWithFallbacks)


def test_agent_models_uses_the_role_setting() -> None:
    models = AgentModels(load_settings({"OPENROUTER_API_KEY": "k", "KAABIL_LLM_GUIDE": "g/model"}).llm)
    assert models.model_id("guide") == "g/model"
    assert models.model_id("career") == DEFAULT_LLM
    chat = models.chat("guide")
    assert isinstance(chat, ChatOpenAI) and chat.model_name == "g/model"


def test_usage_tracker_reads_openrouter_cost() -> None:
    t = llm.UsageTracker()
    run = uuid4()
    t.on_chat_model_start({}, [], run_id=run)
    result = LLMResult(
        generations=[[ChatGeneration(message=AIMessage("hi"))]],
        llm_output={
            "token_usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.0002},
            "model_name": "a/one",
        },
    )
    t.on_llm_end(result, run_id=run)
    assert t.calls[0].model == "a/one"
    assert (t.calls[0].prompt_tokens, t.calls[0].completion_tokens) == (10, 5)
    assert t.total_cost == 0.0002
