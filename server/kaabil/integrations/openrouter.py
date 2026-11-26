"""OpenRouter's Decisions API and schema-validated chat completions.

Decisions are NOT chat completions: https://openrouter.ai/docs/guides/features/decisions
Provider calls are traced as redacted copies; credentials never enter a span.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from typing import Any, Literal, Protocol

import httpx
from pydantic import ValidationError

from kaabil.integrations.tracing import trace_output, trace_span, trace_usage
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


AgentRole = Literal["profile", "career", "vision"]
"""Which model list a structured call uses: Know me's (and translation's), Plan my path's, or the
Proof Checker's (a model that can see photos)."""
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
        vision_model: str | None = None,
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
            # The fallback may not see images; the profile model (Nemotron VL) can.
            "vision": tuple(dict.fromkeys(m for m in (vision_model, profile_model) if m)),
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
            completion = path == "/api/v1/chat/completions"
            with trace_span(
                "openrouter.chat" if completion else "openrouter.decisions",
                run_type="llm" if completion else "tool",
                inputs=payload,
                metadata={
                    "ls_provider": "openrouter",
                    "ls_model_name": payload.get("model"),
                    "endpoint": path,
                    "attempt": attempt + 1,
                },
            ) as span:
                try:
                    response = await self._http.post(path, json=payload)
                except httpx.HTTPError as exc:
                    error = OpenRouterError(f"OpenRouter request failed ({type(exc).__name__})")
                    if span is not None:
                        span.end(error=type(exc).__name__)
                else:
                    if span is not None:
                        span.add_metadata({"http_status": response.status_code})
                    if response.status_code < 400:
                        try:
                            body = response.json()
                        except ValueError as exc:
                            raise OpenRouterError("OpenRouter returned invalid JSON") from exc
                        if not isinstance(body, dict) or "error" in body:
                            raise OpenRouterError("OpenRouter returned an unexpected response")
                        trace_output(span, body)
                        trace_usage(span, body)
                        if span is not None and isinstance(body.get("model"), str):
                            span.add_metadata({"ls_model_name": body["model"]})
                        return body
                    error = OpenRouterError(
                        f"OpenRouter answered HTTP {response.status_code}",
                        status=response.status_code,
                        retryable=response.status_code not in {401, 402, 403},
                    )
                    if span is not None:
                        span.end(error=f"HTTP {response.status_code}")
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
        with trace_span(
            "openrouter.structured",
            inputs={
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": context},
                ]
            },
            metadata={"task": schema.__name__, "agent_role": role},
        ) as span:
            result = await self._structured(system, context, schema, role=role, max_tokens=max_tokens)
            trace_output(span, result.model_dump(mode="json"))
            return result

    async def see[T: Model](self, system: str, context: str, image_jpeg: bytes, schema: type[T]) -> T:
        """A structured answer about one photo (Proof Checker). The photo is sent as a data URL."""
        url = "data:image/jpeg;base64," + base64.b64encode(image_jpeg).decode("ascii")
        content: list[dict[str, Any]] = [
            {"type": "text", "text": context},
            {"type": "image_url", "image_url": {"url": url}},
        ]
        with trace_span(
            "openrouter.see",
            inputs={
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}]
            },
            metadata={"task": schema.__name__, "agent_role": "vision"},
        ) as span:
            result = await self._structured(system, content, schema, role="vision", max_tokens=600)
            trace_output(span, result.model_dump(mode="json"))
            return result

    async def _structured[T: Model](
        self,
        system: str,
        context: str | list[dict[str, Any]],
        schema: type[T],
        *,
        role: AgentRole,
        max_tokens: int,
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
                    with trace_span(
                        "openrouter.validate",
                        inputs={"content": content},
                        metadata={"task": schema.__name__, "model": model},
                    ) as validation:
                        result = schema.model_validate_json(content)
                        trace_output(validation, result.model_dump(mode="json"))
                        return result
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
