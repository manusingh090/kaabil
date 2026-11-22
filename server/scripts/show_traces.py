"""Print recent LangSmith traces in the terminal, without opening the LangSmith site.

    uv run --env-file .env python -m scripts.show_traces              # last 5 chat turns
    uv run --env-file .env python -m scripts.show_traces --limit 20
    uv run --env-file .env python -m scripts.show_traces --thread <thread_id>
    uv run --env-file .env python -m scripts.show_traces --errors     # only turns that failed
    uv run --env-file .env python -m scripts.show_traces --details    # short input and output text

Read only. Needs LANGSMITH_API_KEY with read access, plus LANGSMITH_AGENT_ID and
LANGSMITH_AGENT_ENVIRONMENT (see LANGSMITH.md). Each step shows its type, time, tokens and cost.
"""

import argparse
import asyncio
import os
from typing import Any

from langsmith.types.run_select_field import RunSelectField

from kaabil.integrations.tracing import tracing_client

FIELDS: list[RunSelectField] = [
    "ID",
    "NAME",
    "RUN_TYPE",
    "START_TIME",
    "LATENCY_SECONDS",
    "ERROR_PREVIEW",
    "TOTAL_TOKENS",
    "TOTAL_COST",
    "TRACE_ID",
    "THREAD_ID",
    "PARENT_RUN_IDS",
    "DOTTED_ORDER",
]
PREVIEW_FIELDS: list[RunSelectField] = ["INPUTS_PREVIEW", "OUTPUTS_PREVIEW"]


def short(text: str | None, width: int = 100) -> str:
    one_line = " ".join((text or "").split())
    return one_line if len(one_line) <= width else one_line[: width - 3] + "..."


def step_line(run: Any, depth: int) -> str:
    took = f"{run.latency_seconds:6.2f}s" if run.latency_seconds is not None else "   ...  "
    tokens = f"  {run.total_tokens} tokens" if run.total_tokens else ""
    cost = f"  ${run.total_cost:.5f}" if run.total_cost else ""
    error = f"  ERROR: {short(run.error_preview, 80)}" if run.error_preview else ""
    name = "  " * depth + (run.name or "?")
    return f"   {run.run_type or '':6} {name:34} {took}{tokens}{cost}{error}"


async def show(limit: int, thread: str | None, errors: bool, details: bool) -> None:
    if not os.environ.get("LANGSMITH_API_KEY"):
        raise SystemExit("Set LANGSMITH_API_KEY in server/.env first")
    client = tracing_client()
    agent = await asyncio.to_thread(client.agents.retrieve, os.environ["LANGSMITH_AGENT_ID"])
    environment = os.environ["LANGSMITH_AGENT_ENVIRONMENT"].upper()
    selected = next((env for env in agent.environments if str(env.environment) == environment), None)
    if selected is None:
        raise SystemExit(f"Agent {agent.id} has no environment {environment}")
    project_ids = [str(selected.tracer_session_id)]
    fields = FIELDS + PREVIEW_FIELDS if details else FIELDS

    optional: dict[str, Any] = {}
    if thread:
        optional["filter"] = f'eq(thread_id, "{thread.replace(chr(34), "")}")'
    if errors:
        optional["tree_filter"] = 'eq(status, "error")'
    roots: list[Any] = []
    async for root in client.runs.query(
        project_ids=project_ids, is_root=True, selects=fields, page_size=limit, **optional
    ):
        roots.append(root)
        if len(roots) >= limit:
            break
    if not roots:
        print(f"No traces found for agent {agent.id}, environment {environment}.")
        return

    for root in roots:
        started = root.start_time.astimezone().strftime("%Y-%m-%d %H:%M:%S") if root.start_time else "?"
        print(f"\n== {root.name}  {started}  thread {root.thread_id or '-'}")
        print(step_line(root, 0))
        steps = [
            run
            async for run in client.runs.query(
                project_ids=project_ids, trace_id=str(root.trace_id), selects=fields
            )
            if run.id != root.id
        ]
        for run in sorted(steps, key=lambda r: r.dotted_order or ""):
            print(step_line(run, len(run.parent_run_ids or [])))
            if details:
                if run.inputs_preview:
                    print(f"{'':12}in:  {short(run.inputs_preview)}")
                if run.outputs_preview:
                    print(f"{'':12}out: {short(run.outputs_preview)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Print recent LangSmith traces for Kaabil.")
    parser.add_argument("--limit", type=int, default=5, help="how many chat turns to show (default 5)")
    parser.add_argument("--thread", help="only this conversation's thread_id")
    parser.add_argument("--errors", action="store_true", help="only turns where a step failed")
    parser.add_argument("--details", action="store_true", help="also print short input and output text")
    args = parser.parse_args()
    asyncio.run(show(args.limit, args.thread, args.errors, args.details))


if __name__ == "__main__":
    main()
