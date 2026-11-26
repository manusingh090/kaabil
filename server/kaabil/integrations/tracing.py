"""LangSmith spans for custom HTTP clients, with redacted copies of trace data.

The graph retains its native LangChain tracing. A request context gives graph and provider
spans the same client and thread metadata; the actual model payloads are never changed.
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from typing import Any, Literal, cast

import langsmith as ls
from langchain_core.tracers.langchain import wait_for_all_tracers
from langsmith.run_helpers import get_tracing_context
from langsmith.schemas import ExtractedUsageMetadata
from pydantic import BaseModel

from kaabil.integrations.privacy import redact

logger = logging.getLogger(__name__)
_student_name: ContextVar[str] = ContextVar("trace_student_name", default="")
PRIVATE_KEYS = frozenset(
    {
        "name",
        "first_name",
        "student_id",
        "phone",
        "phone_hash",
        "email",
        "aadhaar",
        "bank_account",
        "family_income_inr_year",
        "gender",
        "caste",
        "religion",
        "disability",
        "authorization",
        "api_key",
        "api-subscription-key",
        "access_token",
        "audio_token",
        "audio_url",
        "reply_audio_url",
        "request_hash",
    }
)
SECRET = re.compile(r"\b(?:sk[-_][A-Za-z0-9_-]{8,}|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)\b")


def sanitize(value: Any) -> Any:
    """Keep trace structure, redact identifiers/private fields, and replace binary data with size."""
    if isinstance(value, BaseModel):
        return sanitize(value.model_dump(mode="python"))
    if isinstance(value, Mapping):
        private_fact = value.get("key") in PRIVATE_KEYS if isinstance(value.get("key"), str) else False
        return {
            str(key): "[removed]"
            if str(key).lower() in PRIVATE_KEYS or (private_fact and key == "value")
            else {"clips": len(item)}
            if key == "audios" and isinstance(item, list)
            else sanitize(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [sanitize(item) for item in value]
    if isinstance(value, bytes):
        return {"bytes": len(value)}
    if isinstance(value, str):
        if value.startswith("data:"):
            # Photos sent to a vision model: keep the size, never the picture.
            return {"data_url_chars": len(value)}
        # Model prompts and structured answers often embed another JSON document.
        if value.lstrip().startswith(("{", "[")):
            try:
                return json.dumps(sanitize(json.loads(value)), ensure_ascii=False)
            except (ValueError, RecursionError):
                pass
        text = SECRET.sub("[secret removed]", redact(value, _student_name.get()))
        for key in ("LANGSMITH_API_KEY", "OPENROUTER_API_KEY", "SARVAM_API_KEY"):
            secret = os.environ.get(key)
            if secret:
                text = text.replace(secret, "[secret removed]")
        return text
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return f"[{type(value).__name__}]"


def sanitized_dict(value: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = sanitize(value)
    return result


@lru_cache(maxsize=1)
def tracing_client() -> ls.Client:
    return ls.Client(
        hide_inputs=True
        if os.environ.get("LANGSMITH_HIDE_INPUTS", "false").lower() == "true"
        else sanitized_dict,
        hide_outputs=True
        if os.environ.get("LANGSMITH_HIDE_OUTPUTS", "false").lower() == "true"
        else sanitized_dict,
        hide_metadata=sanitized_dict,
        timeout_ms=3000,
    )


@contextmanager
def student_trace_name(name: str) -> Iterator[None]:
    token = _student_name.set(name)
    try:
        yield
    finally:
        _student_name.reset(token)


@contextmanager
def trace_span(
    name: str,
    *,
    run_type: Literal["chain", "llm", "tool"] = "chain",
    inputs: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
) -> Iterator[ls.RunTree | None]:
    context = get_tracing_context()
    enabled = context["enabled"]
    if enabled is None:
        enabled = os.environ.get("LANGSMITH_TRACING", "false").lower() == "true" and bool(
            os.environ.get("LANGSMITH_API_KEY")
        )
    if not enabled:
        # Also suppress automatic graph tracing when a tracing key has not been set.
        with ls.tracing_context(enabled=False):
            yield None
        return
    client = context["client"] or tracing_client()
    details = {"app": "kaabil", **(context["metadata"] or {}), **(metadata or {})}
    parent = ls.get_current_run_tree()
    graph_parent = ls.RunTree.from_runnable_config(None, client=client)
    if graph_parent is not None and (parent is None or graph_parent.dotted_order > parent.dotted_order):
        parent = graph_parent
    failure: BaseException | None = None
    with ls.tracing_context(client=client, enabled=enabled, metadata=details):
        with ls.trace(
            name,
            run_type=run_type,
            inputs=sanitized_dict(inputs or {}),
            metadata=sanitized_dict(details),
            parent=parent,
            client=client,
        ) as run:
            try:
                yield run
            except BaseException as exc:
                # Validation exceptions and provider errors can contain request data.
                # Log the type, then rethrow after the SDK context exits normally.
                run.end(error=type(exc).__name__)
                failure = exc
            else:
                run.end()
        if failure is not None:
            raise failure


def trace_output(run: ls.RunTree | None, output: dict[str, Any]) -> None:
    if run is not None:
        run.set(outputs=sanitized_dict(output))


def trace_input(inputs: dict[str, Any]) -> None:
    run = ls.get_current_run_tree()
    if run is not None:
        run.set(inputs=sanitized_dict(inputs))


def trace_usage(run: ls.RunTree | None, body: dict[str, Any]) -> None:
    if run is None or not isinstance(body.get("usage"), dict):
        return
    usage = body["usage"]
    normalized: dict[str, Any] = {}
    for source, target in (
        ("prompt_tokens", "input_tokens"),
        ("completion_tokens", "output_tokens"),
        ("input_tokens", "input_tokens"),
        ("output_tokens", "output_tokens"),
        ("total_tokens", "total_tokens"),
        ("cost", "total_cost"),
    ):
        value = usage.get(source)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
            normalized[target] = value
    if normalized:
        if (
            "total_tokens" not in normalized
            and "input_tokens" in normalized
            and "output_tokens" in normalized
        ):
            normalized["total_tokens"] = normalized["input_tokens"] + normalized["output_tokens"]
        run.set(usage_metadata=cast(ExtractedUsageMetadata, normalized))


def flush_traces() -> None:
    if tracing_client.cache_info().currsize:
        try:
            wait_for_all_tracers()
            tracing_client().flush(timeout=5)
        except Exception as exc:
            logger.warning("LangSmith flush unavailable: %s", type(exc).__name__)
