"""Send synthetic conversations through the real graph/providers, then locate their LangSmith runs.

    uv run --env-file .env python -m scripts.try_tracing

Uses temporary in-memory checkpoints and synthetic student text, with no database writes.
Makes real billable provider calls. Set SARVAM_API_KEY to include speech/translation checks.
"""

import asyncio
import os
import uuid
from typing import Any, Literal

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver

from kaabil.core.config import load_settings
from kaabil.integrations.graph.runtime import build_graph
from kaabil.integrations.graph.state import GuideState, TurnInput
from kaabil.integrations.openrouter import OpenRouterClient
from kaabil.integrations.tracing import flush_traces, trace_output, trace_span, tracing_client
from kaabil.services.voice_service import build_voice_service


async def run() -> None:
    settings = load_settings()
    s = settings.openrouter
    if not s.api_key or not os.environ.get("LANGSMITH_API_KEY"):
        raise SystemExit("Set OPENROUTER_API_KEY and LANGSMITH_API_KEY in server/.env first")
    api = OpenRouterClient(
        s.api_key,
        decider_model=s.decider_model,
        profile_model=s.profile_model,
        fallback_model=s.fallback_model,
        base_url=s.base_url,
        timeout_s=s.timeout_s,
        max_retries=s.max_retries,
    )
    voice = build_voice_service(settings)
    trace_ids: list[str] = []
    thread_id = uuid.uuid4().hex[:24]
    student_id = uuid.uuid4().hex[:24]
    graph = build_graph(api, InMemorySaver())
    requests: list[tuple[Literal["start", "answer"], str]] = [
        ("start", ""),
        ("answer", "I study in Class 10 in Pune."),
    ]
    try:
        for action, text in requests:
            message_id = str(uuid.uuid4())
            metadata = {"thread_id": thread_id, "message_id": message_id, "lang": "en", "smoke_test": True}
            config: RunnableConfig = {"configurable": {"thread_id": thread_id}, "metadata": metadata}
            with trace_span(
                "kaabil.tracing.smoke", inputs={"text": text, "action": action}, metadata=metadata
            ) as root:
                if root is None:
                    raise RuntimeError("Tracing is disabled; set LANGSMITH_TRACING=true")
                trace_ids.append(str(root.id))
                if voice is not None and text:
                    spoken = await voice.say(text, "en")
                    heard = await voice.hear(spoken.audio_wav, "synthetic.wav", "en")
                    print(
                        "Speech round trip:", "received transcript" if heard.text_en else "empty transcript"
                    )
                    await voice.translate_text("I like repairing phones.", "en", "hi")
                inputs: TurnInput = {
                    "thread_id": thread_id,
                    "student_id": student_id,
                    "message_id": message_id,
                    "lang": "en",
                    "button": "profile" if action == "start" else None,
                    "action": action,
                    "message": text,
                }
                state = GuideState.model_validate(await graph.ainvoke(inputs, config))
                trace_output(root, {"reply_text": state.reply, "stage": state.stage})
                print("Graph stage:", state.stage)
        await asyncio.to_thread(flush_traces)
        client = tracing_client()
        agent = await asyncio.to_thread(client.agents.retrieve, os.environ["LANGSMITH_AGENT_ID"])
        environment = os.environ["LANGSMITH_AGENT_ENVIRONMENT"].upper()
        selected = next(env for env in agent.environments if str(env.environment) == environment)

        async def read_trace(trace_id: str) -> list[Any]:
            return [
                run
                async for run in client.runs.query(
                    project_ids=[str(selected.tracer_session_id)],
                    trace_id=trace_id,
                    selects=["ID", "NAME"],
                )
            ]

        for trace_id in trace_ids:
            found: list[Any] = []
            for _ in range(6):
                found = await read_trace(trace_id)
                if len(found) > 1:
                    break
                await asyncio.sleep(2)
            print("Trace:", trace_id, "Runs:", sorted(run.name for run in found))
            if len(found) < 2:
                raise RuntimeError("The graph trace has not appeared in the selected LangSmith environment")
        print("Verified agent:", agent.id, "Environment:", environment, "Thread:", thread_id)
    finally:
        await api.aclose()
        if voice is not None:
            await voice.aclose()
        await asyncio.to_thread(flush_traces)


if __name__ == "__main__":
    asyncio.run(run())
