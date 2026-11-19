"""OpenRouter's Decisions API and schema-validated chat completions.

Decisions are NOT chat completions: https://openrouter.ai/docs/guides/features/decisions
No student identifiers, provider response bodies, or API keys are logged here.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Literal, Protocol

import httpx
from pydantic import ValidationError

from kaabil.shared.common import Model

logger = logging.getLogger(__name__)


class OpenRouterError(Exception):
    def __init__(self, message: str, *, status: int | None = None, retryable: bool = True) -> None:
        super().__init__(message)
        self.status = status
        self.retryable = retryable


class OpenRouterRefusal(OpenRouterError):
    """A refusal is not retried against another model."""

    def __init__(self) -> None:
        super().__init__("The model declined this request", retryable=False)


AgentRole = Literal["profile", "career"]
"""Which model list a structured call uses: Know me's (and translation's), or Plan my path's."""
DEFAULT_MAX_TOKENS = 2500


class AgentApi(Protocol):
    async def decide(self, state: str, questions: dict[str, dict[str, Any]]) -> dict[str, Any]: ...

    async def structured[T: Model](
        self,
        system: str,
        context: str,
        schema: type[T],
        *,
        role: AgentRole = "profile",
        max_tokens: int = DEFAULT_MAX_TOKENS,
    ) -> T: ...

    async def aclose(self) -> None: ...


def strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Strict structured outputs require every property, including nullable/defaulted fields."""
    result: dict[str, Any] = json.loads(json.dumps(schema))

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            value.pop("default", None)
            if "properties" in value:
                value["additionalProperties"] = False
                value["required"] = list(value["properties"])
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(result)
    return result


class OpenRouterClient:
    def __init__(
        self,
        api_key: str,
        *,
        decider_model: str,
        profile_model: str,
        fallback_model: str | None = None,
        career_model: str | None = None,
        base_url: str = "https://openrouter.ai",
        timeout_s: float = 30.0,
        max_retries: int = 1,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("Set OPENROUTER_API_KEY")
        self.decider_model = decider_model
        self.models = tuple(dict.fromkeys(m for m in (profile_model, fallback_model) if m))
        self.role_models: dict[AgentRole, tuple[str, ...]] = {
            "profile": self.models,
            "career": tuple(dict.fromkeys(m for m in (career_model or profile_model, fallback_model) if m)),
        }
        self._max_retries = max_retries
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}", "X-OpenRouter-Title": "Kaabil"},
            timeout=timeout_s,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        for attempt in range(self._max_retries + 1):
            try:
                response = await self._http.post(path, json=payload)
            except httpx.HTTPError as exc:
                error = OpenRouterError(f"OpenRouter request failed ({type(exc).__name__})")
            else:
                if response.status_code < 400:
                    try:
                        body = response.json()
                    except ValueError as exc:
                        raise OpenRouterError("OpenRouter returned invalid JSON") from exc
                    if not isinstance(body, dict) or "error" in body:
                        raise OpenRouterError("OpenRouter returned an unexpected response")
                    return body
                error = OpenRouterError(
                    f"OpenRouter answered HTTP {response.status_code}",
                    status=response.status_code,
                    retryable=response.status_code not in {401, 402, 403},
                )
                if response.status_code != 429 and response.status_code < 500:
                    raise error
            if not error.retryable or attempt == self._max_retries:
                raise error
            await asyncio.sleep(0.25 * (2**attempt))
        raise AssertionError("unreachable")

    async def decide(self, state: str, questions: dict[str, dict[str, Any]]) -> dict[str, Any]:
        return await self._post(
            "/api/alpha/decisions", {"model": self.decider_model, "state": state, "questions": questions}
        )

    async def structured[T: Model](
        self,
        system: str,
        context: str,
        schema: type[T],
        *,
        role: AgentRole = "profile",
        max_tokens: int = DEFAULT_MAX_TOKENS,
    ) -> T:
        last_error: OpenRouterError | None = None
        for model in self.role_models[role]:
            # Nemotron's optional reasoning can consume the budget before emitting profile JSON.
            # Non-reasoning models reject this parameter with require_parameters=True.
            model_parameters = (
                {"reasoning": {"enabled": False}} if model == "nvidia/nemotron-3.5-super-vl" else {}
            )
            try:
                body = await self._post(
                    "/api/v1/chat/completions",
                    {
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system},
                            {"role": "user", "content": context},
                        ],
                        "response_format": {
                            "type": "json_schema",
                            "json_schema": {
                                "name": schema.__name__,
                                "strict": True,
                                "schema": strict_schema(schema.model_json_schema()),
                            },
                        },
                        "provider": {"require_parameters": True},
                        "temperature": 0.2,
                        "max_tokens": max_tokens,
                        "stream": False,
                        **model_parameters,
                    },
                )
                choices = body.get("choices")
                if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
                    raise OpenRouterError("OpenRouter returned no completion")
                choice = choices[0]
                message = choice.get("message")
                if not isinstance(message, dict):
                    raise OpenRouterError("OpenRouter returned no message")
                if message.get("refusal") or choice.get("finish_reason") == "content_filter":
                    raise OpenRouterRefusal()
                content = message.get("content")
                if not isinstance(content, str) or choice.get("finish_reason") == "length":
                    raise OpenRouterError("OpenRouter returned an incomplete structured answer")
                try:
                    return schema.model_validate_json(content)
                except ValidationError as exc:
                    raise OpenRouterError("OpenRouter answer did not match the required schema") from exc
            except OpenRouterError as exc:
                if not exc.retryable:
                    raise
                last_error = exc
                logger.warning(
                    "OpenRouter completion failed: model=%s status=%s reason=%s", model, exc.status, exc
                )
        raise last_error or OpenRouterError("No profile model is configured", retryable=False)
