"""LLM client for every agent: LangChain chat models that all go through OpenRouter.

There is one way to reach a model: an OpenRouter model id (e.g. "nvidia/nemotron-3.5-super-vl:free",
"qwen/qwen3-235b-a22b"). To try another model, change the id in the settings
(KAABIL_LLM_<ROLE>); no code changes and no other provider keys. See integrations/README.md.

    model = chat_model("nvidia/nemotron-3.5-super-vl:free", api_key=...)
    turn = structured(ProfileTurnOut, "nvidia/...", fallbacks=("qwen/...",), api_key=...)
    out: ProfileTurnOut = turn.invoke(messages, config={"callbacks": [usage]})

Lessons from the prototype (voice_models&profiler_agent/proto/llm.py), kept here:
- Reasoning is off by default: free models with reasoning "low" often spend every token thinking
  and return an empty reply.
- Paid models are asked to route only to providers that don't keep or train on prompts
  (provider.data_collection = deny). ":free" models have no such provider, so the filter is dropped
  for them (OpenRouter answers 404 otherwise): use fictional student data with free models.
- Long structured answers need room: a too-small max_tokens cuts the JSON off mid-way.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.outputs import LLMResult
from langchain_core.runnables import Runnable
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, SecretStr

OPENROUTER_URL = "https://openrouter.ai/api/v1"
HEADERS = {"HTTP-Referer": "https://github.com/manusingh090/kaabil", "X-Title": "Kaabil"}

StructuredMethod = Literal["json_schema", "function_calling", "json_mode"]


class LLMNotConfigured(RuntimeError):
    """OPENROUTER_API_KEY is not set."""


def extra_body(model_id: str, reasoning: str = "off") -> dict[str, Any]:
    """OpenRouter-only request fields: usage with cost, reasoning switch, privacy routing."""
    body: dict[str, Any] = {"usage": {"include": True}}
    if reasoning == "off":
        body["reasoning"] = {"enabled": False}
    elif reasoning:
        body["reasoning"] = {"effort": reasoning, "exclude": True}
    if not model_id.endswith(":free"):
        body["provider"] = {"data_collection": "deny"}
    return body


def chat_model(
    model_id: str,
    *,
    api_key: str | None,
    base_url: str = OPENROUTER_URL,
    reasoning: str = "off",
    temperature: float = 0.3,
    max_tokens: int = 1500,
    timeout_s: float = 90.0,
    max_retries: int = 2,
) -> BaseChatModel:
    """One OpenRouter model as a LangChain chat model."""
    if not api_key:
        raise LLMNotConfigured("Set OPENROUTER_API_KEY in server/.env")
    return ChatOpenAI(
        model_name=model_id,
        openai_api_key=SecretStr(api_key),
        openai_api_base=base_url,
        temperature=temperature,
        max_tokens=max_tokens,
        request_timeout=timeout_s,
        max_retries=max_retries,
        default_headers=HEADERS,
        extra_body=extra_body(model_id, reasoning),
    )


def with_fallbacks(model_id: str, fallbacks: Sequence[str] = (), **kw: Any) -> Runnable[Any, Any]:
    """The main model, then each fallback id in order if a call fails."""
    main = chat_model(model_id, **kw)
    if not fallbacks:
        return main
    return main.with_fallbacks([chat_model(m, **kw) for m in fallbacks])


def structured[Out: BaseModel](
    schema: type[Out],
    model_id: str,
    fallbacks: Sequence[str] = (),
    method: StructuredMethod = "json_schema",
    **kw: Any,
) -> Runnable[Any, Out]:
    """A runnable that returns a validated `schema` object, trying fallback models in order.

    Structured output is attached to each model before the fallbacks are chained, so a fallback
    model also returns the same Pydantic type.
    """

    def one(mid: str) -> Runnable[Any, Out]:
        r: Runnable[Any, Any] = chat_model(mid, **kw).with_structured_output(schema, method=method)
        return r

    main = one(model_id)
    if not fallbacks:
        return main
    return main.with_fallbacks([one(m) for m in fallbacks])


@dataclass
class Call:
    model: str
    seconds: float
    prompt_tokens: int
    completion_tokens: int
    cost: float | None


@dataclass(eq=False)  # callbacks must stay hashable
class UsageTracker(BaseCallbackHandler):
    """Pass in `config={"callbacks": [tracker]}` to record time, tokens and OpenRouter cost per call."""

    calls: list[Call] = field(default_factory=list)
    _started: dict[UUID, float] = field(default_factory=dict)

    def on_chat_model_start(
        self, serialized: dict[str, Any], messages: Any, *, run_id: UUID, **kw: Any
    ) -> None:
        self._started[run_id] = time.perf_counter()

    def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kw: Any) -> None:
        seconds = time.perf_counter() - self._started.pop(run_id, time.perf_counter())
        usage = dict((response.llm_output or {}).get("token_usage") or {})
        model = str((response.llm_output or {}).get("model_name", ""))
        if not usage:  # some versions only put usage on the message
            for gens in response.generations:
                for g in gens:
                    meta = getattr(getattr(g, "message", None), "response_metadata", {}) or {}
                    usage = dict(meta.get("token_usage") or {})
                    model = model or str(meta.get("model_name", ""))
        cost = usage.get("cost")
        self.calls.append(
            Call(
                model=model,
                seconds=round(seconds, 3),
                prompt_tokens=int(usage.get("prompt_tokens") or 0),
                completion_tokens=int(usage.get("completion_tokens") or 0),
                cost=float(cost) if cost is not None else None,
            )
        )

    @property
    def total_cost(self) -> float:
        return round(sum(c.cost or 0.0 for c in self.calls), 6)

    @property
    def total_seconds(self) -> float:
        return round(sum(c.seconds for c in self.calls), 3)
