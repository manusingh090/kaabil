"""One LLM interface: complete_json(task, prompt, schema).

- LLM_PROVIDER: fake (no model; callers use their deterministic fallbacks), local (Ollama/vLLM at LLM_BASE_URL),
  or groq. local and groq both speak the OpenAI chat-completions API; the model comes from LLM_MODEL.
- Every call is cached by sha256(task + prompt) in llm_cache.
- PII is stripped here, centrally, so no call site can forget it.
- Raises LLMUnavailable when the provider is fake or fails; every caller has a deterministic fallback.
"""
from __future__ import annotations

import hashlib
import json
from typing import Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.models import LlmCache
from app.services.pii import strip_pii

T = TypeVar("T", bound=BaseModel)
GROQ_BASE_URL = "https://api.groq.com/openai/v1"


class LLMUnavailable(RuntimeError):
    pass


class LLMClient(Protocol):
    name: str

    def complete(self, system: str, prompt: str) -> str:
        """Return the raw model text (expected to be one JSON object)."""


class OpenAICompatClient:
    """Any OpenAI-compatible chat-completions server: Groq, Ollama (/v1), vLLM."""

    def __init__(self, name: str, base_url: str, model: str, api_key: str = "", timeout: float = 60.0) -> None:
        self.name = name
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._api_key = api_key
        self._model = model
        self._timeout = timeout

    def complete(self, system: str, prompt: str) -> str:
        response = httpx.post(
            self._url,
            headers={"Authorization": f"Bearer {self._api_key}"} if self._api_key else {},
            json={
                "model": self._model,
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            },
            timeout=self._timeout,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]


def build_llm(provider: str, *, base_url: str, model: str, groq_api_key: str) -> LLMClient | None:
    if provider == "groq":
        return OpenAICompatClient("groq", GROQ_BASE_URL, model, groq_api_key, timeout=30.0)
    if provider == "local":
        return OpenAICompatClient("local", base_url, model)
    return None  # fake: every caller falls back to its deterministic path


def cache_key(task: str, prompt: str) -> str:
    return hashlib.sha256(f"{task}\n{prompt}".encode()).hexdigest()


def complete_json(llm: LLMClient | None, db: Session, task: str, prompt: str, schema: type[T]) -> T:
    if llm is None:
        raise LLMUnavailable("LLM_PROVIDER=fake: using the deterministic fallback")
    prompt = strip_pii(prompt)
    key = cache_key(task, prompt)
    cached = db.get(LlmCache, key)
    if cached is not None:
        try:
            return schema.model_validate(cached.response)
        except ValidationError:
            db.delete(cached)
            db.flush()

    system = (
        f"You are Kaabil's {task} engine for rural Indian students. "
        "Reply with ONE JSON object only, no prose, matching this JSON schema:\n"
        + json.dumps(schema.model_json_schema(), ensure_ascii=False)
    )
    error = ""
    for _attempt in range(2):
        user_prompt = prompt if not error else f"{prompt}\n\nYour previous reply was invalid ({error}). Reply again with valid JSON only."
        try:
            raw = llm.complete(system, user_prompt)
        except (httpx.HTTPError, KeyError, IndexError) as exc:
            raise LLMUnavailable(f"{getattr(llm, 'name', 'llm')} call failed: {exc}") from exc
        try:
            parsed = schema.model_validate(json.loads(raw))
        except (json.JSONDecodeError, ValidationError, TypeError) as exc:
            error = str(exc)[:300]
            continue
        db.merge(LlmCache(key=key, task=task, response=parsed.model_dump(mode="json")))
        db.flush()
        return parsed
    raise LLMUnavailable(f"LLM returned invalid JSON for task {task!r}: {error}")
