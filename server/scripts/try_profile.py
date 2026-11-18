"""Try the Guide/Profile graph in English without running FastAPI or MongoDB.

    uv run --env-file .env python -m scripts.try_profile

This console uses temporary checkpoints. The HTTP server uses MongoDB by default.
"""

import asyncio
import uuid

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver

from kaabil.core.config import load_settings
from kaabil.integrations.graph.runtime import build_graph
from kaabil.integrations.graph.state import GuideState, TurnInput
from kaabil.integrations.openrouter import OpenRouterClient


async def run() -> None:
    settings = load_settings().openrouter
    if not settings.api_key:
        raise SystemExit("Set OPENROUTER_API_KEY in server/.env first")
    api = OpenRouterClient(
        settings.api_key,
        decider_model=settings.decider_model,
        profile_model=settings.profile_model,
        fallback_model=settings.fallback_model,
        base_url=settings.base_url,
        timeout_s=settings.timeout_s,
        max_retries=settings.max_retries,
    )
    try:
        graph = build_graph(api, InMemorySaver())
        thread_id = uuid.uuid4().hex[:24]
        config: RunnableConfig = {"configurable": {"thread_id": thread_id}}
        inputs: TurnInput = {
            "thread_id": thread_id,
            "student_id": uuid.uuid4().hex[:24],
            "message_id": str(uuid.uuid4()),
            "lang": "en",
            "button": "profile",
            "action": "start",
        }
        state = GuideState.model_validate(await graph.ainvoke(inputs, config))
        while True:
            reply = (
                "Profile confirmed in this console. Use the HTTP API to save it and request a teacher check."
                if state.stage == "saved"
                else state.reply
            )
            print(f"\nKaabil [{state.stage}, {state.profile.asked}/5]: {reply}")
            if state.stage in {"saved", "alert"}:
                break
            text = await asyncio.to_thread(input, "You (English; /quit to stop): ")
            if text.strip() == "/quit":
                break
            state = GuideState.model_validate(
                await graph.ainvoke(
                    {
                        "message_id": str(uuid.uuid4()),
                        "button": None,
                        "action": "agree"
                        if state.stage == "readback" and text.strip().lower() == "yes"
                        else "answer",
                        "message": text,
                    },
                    config,
                )
            )
        print("\nProfile:", state.profile.fields.model_dump_json(indent=2))
    finally:
        await api.aclose()


if __name__ == "__main__":
    asyncio.run(run())
