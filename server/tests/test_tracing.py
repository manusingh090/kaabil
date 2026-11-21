"""Trace hierarchy, retry accounting and privacy checks without external services."""

import asyncio
import json

import httpx
import langsmith as ls
import pytest

from kaabil.integrations.agents.profile import ProfileTurnOut
from kaabil.integrations.openrouter import OpenRouterClient, OpenRouterError
from kaabil.integrations.tracing import sanitize, student_trace_name, trace_output, trace_span, trace_usage
from tests.agent_fakes import STORY, story_answers


def local_client() -> ls.Client:
    return ls.Client(
        api_key="test-key",
        api_url="http://127.0.0.1:1",
        auto_batch_tracing=False,
        info={"batch_ingest_config": {}},
    )


def descendants(run: ls.RunTree) -> list[ls.RunTree]:
    return [child for direct in run.child_runs for child in [direct, *descendants(direct)]]


def test_trace_copies_redact_nested_json_private_facts_and_audio(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANGSMITH_API_KEY", "tracing-key-never-export")
    original = {
        "messages": [
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "student_id": "private-id",
                        "family_income_inr_year": 123456,
                        "gender": "female",
                        "text": "Riya: +919800000001, riya@example.com; tracing-key-never-export",
                    }
                ),
            }
        ],
        "facts": [{"key": "gender", "value": "female"}],
        "audio": b"private audio",
        "audios": ["private-base64"],
        "reply_audio_url": "signed-private-link",
    }
    with student_trace_name("Riya"):
        result = sanitize(original)
    serialized = json.dumps(result)
    for private in (
        "private-id",
        "123456",
        "female",
        "Riya",
        "9800000001",
        "riya@example.com",
        "tracing-key-never-export",
        "private-base64",
        "signed-private-link",
    ):
        assert private not in serialized
    assert result["audio"] == {"bytes": 13} and result["audios"] == {"clips": 1}
    assert original["audio"] == b"private audio", "only trace copies may be changed"


def test_no_key_disables_native_and_custom_tracing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)
    with trace_span("without-key") as run:
        assert run is None
        assert ls.get_tracing_context()["enabled"] is False


def test_decisions_usage_format_preserves_tokens_without_inventing_unknown_usage() -> None:
    with ls.tracing_context(enabled="local", client=local_client(), project_name="tracing-tests"):
        with trace_span("decisions", run_type="tool") as run:
            assert run is not None
            trace_usage(run, {"usage": {"input_tokens": 572, "output_tokens": 8, "cost": 0.00000572}})
            assert run.metadata["usage_metadata"]["total_tokens"] == 580
        with trace_span("unknown-usage", run_type="tool") as unknown:
            assert unknown is not None
            trace_usage(unknown, {})
            assert "usage_metadata" not in unknown.metadata


def test_retries_and_fallback_are_separate_children_with_usage() -> None:
    attempts: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        model = json.loads(request.content)["model"]
        attempts.append(model)
        if len(attempts) == 1:
            return httpx.Response(429, json={"error": "provider-private-response"})
        content = "invalid JSON" if model == "primary" else json.dumps(story_answers()[0])
        return httpx.Response(
            200,
            json={
                "model": model,
                "choices": [{"message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30, "cost": 0.001},
            },
        )

    async def work() -> ls.RunTree:
        api = OpenRouterClient(
            "provider-key",
            decider_model="decider",
            profile_model="primary",
            fallback_model="fallback",
            max_retries=1,
            transport=httpx.MockTransport(respond),
        )
        try:
            with ls.tracing_context(enabled="local", client=local_client(), project_name="tracing-tests"):
                with trace_span("kaabil.chat.turn", metadata={"thread_id": "conversation-1"}) as root:
                    assert root is not None
                    result = await api.structured("Task", STORY, ProfileTurnOut)
                    assert result.extracted.skills == ["phone repair"]
                    trace_output(root, result.model_dump(mode="json"))
                return root
        finally:
            await api.aclose()

    root = asyncio.run(work())
    spans = descendants(root)
    calls = [span for span in spans if span.name == "openrouter.chat"]
    assert attempts == ["primary", "primary", "fallback"] and len(calls) == 3
    assert [span.metadata["attempt"] for span in calls] == [1, 2, 1]
    assert calls[0].error == "HTTP 429"
    assert calls[-1].metadata["usage_metadata"]["input_tokens"] == 20
    assert calls[-1].metadata["usage_metadata"]["total_cost"] == 0.001
    assert any(span.name == "openrouter.validate" and span.error == "ValidationError" for span in spans)
    assert all(span.metadata["thread_id"] == "conversation-1" for span in spans)
    assert root.error is None and all(span.trace_id == root.trace_id for span in spans)


def test_failed_decision_trace_never_contains_provider_error_body() -> None:
    async def work() -> ls.RunTree:
        api = OpenRouterClient(
            "secret-provider-key",
            decider_model="decider",
            profile_model="primary",
            max_retries=0,
            transport=httpx.MockTransport(
                lambda _: httpx.Response(
                    401,
                    json={"error": "secret-provider-key private student details"},
                )
            ),
        )
        try:
            with ls.tracing_context(enabled="local", client=local_client(), project_name="tracing-tests"):
                with trace_span("turn", metadata={"thread_id": "decision-thread"}) as root:
                    assert root is not None
                    with pytest.raises(OpenRouterError):
                        await api.decide("Student context", {})
                return root
        finally:
            await api.aclose()

    root = asyncio.run(work())
    call = root.child_runs[0]
    assert call.name == "openrouter.decisions" and call.run_type == "tool"
    assert call.metadata["http_status"] == 401 and call.error == "OpenRouterError"
    assert "secret-provider-key" not in json.dumps(call.model_dump(), default=str)


def test_parallel_turns_keep_separate_parents_and_thread_metadata() -> None:
    async def turn(thread: str) -> ls.RunTree:
        with trace_span("turn", metadata={"thread_id": thread}) as root:
            assert root is not None
            await asyncio.sleep(0)
            with trace_span("child") as child:
                assert child is not None and child.parent_run_id == root.id
            return root

    async def work() -> list[ls.RunTree]:
        with ls.tracing_context(enabled="local", client=local_client(), project_name="tracing-tests"):
            return list(await asyncio.gather(turn("one"), turn("two")))

    roots = asyncio.run(work())
    assert roots[0].id != roots[1].id
    assert [run.child_runs[0].metadata["thread_id"] for run in roots] == ["one", "two"]
