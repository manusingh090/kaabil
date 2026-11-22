# LangSmith tracing

Kaabil sends its graph, OpenRouter and Sarvam calls to the registered LangSmith agent **kabbil**,
environment **local**, at **https://api.smith.langchain.com**. The backend continues running locally.

## Setup

From `server/`, copy `.env.example` to `.env` only if you do not already have a local `.env`.
Set your existing provider keys and the LangSmith key from the workspace containing `kabbil`:

```dotenv
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your-workspace-key
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
LANGSMITH_AGENT_ID=kabbil
LANGSMITH_AGENT_ENVIRONMENT=local
```

If the key requires explicit workspace selection, set `LANGSMITH_WORKSPACE_ID` too. Remove legacy
`LANGSMITH_PROJECT`, `LANGCHAIN_PROJECT` and `LANGCHAIN_SESSION` destination overrides from the runtime.
Never commit `.env`. The environment is loaded with `uv run --env-file .env ...`, before imports.

```powershell
uv sync --python 3.12 --locked
docker compose up -d
uv run --env-file .env uvicorn kaabil.main:app --reload
```

Send requests through `POST /chat/turn`. In LangSmith, open **kabbil**, choose **Local**, then open
**Tracing** or **Threads**. The same conversation uses the same `thread_id` metadata on every run;
each execution gets a separate trace ID and carries its `message_id`.

## What appears

- `kaabil.chat.turn`: request-level root, including reply, workflow, stage and `replayed` metadata.
- Native LangGraph runs for the Guide and Profile, Career or Eligibility node.
- `openrouter.decisions`: the Decisions API request, model and typed answers; rendered as a custom tool.
- `openrouter.structured`: a logical schema-constrained operation, containing one `openrouter.chat`
  LLM run per HTTP attempt. Retry attempt numbers start at 1 for each model. Fallback models appear
  separately. `openrouter.validate` records schema failures, even when the fallback eventually succeeds.
- `sarvam.speech-to-text`, `sarvam.translate`, `sarvam.text-to-speech`: voice provider operations.

LLM runs retain provider-reported token usage and cost before conversion into the typed agent answer.
Usage stays unknown when the provider does not return it. Speech/translation runs are tools, so they
do not pretend to have chat-model token pricing. A cached `message_id` replay records a root with
`replayed=true` and makes no new provider calls. Resume requests run only unfinished graph work.

Tracing sends copies of inputs and outputs; it never changes the payload sent to a model. Copies
redact known phone/email/Aadhaar patterns, credentials, identifiers and structured private facts.
The known account name is redacted during processing. Audio is represented by its byte size or clip
count, and signed audio URLs are omitted. Provider error bodies are not logged. These deterministic
rules are not complete de-identification of arbitrary prose. For sensitive deployments, set
`LANGSMITH_HIDE_INPUTS=true` and `LANGSMITH_HIDE_OUTPUTS=true`, or extend the redaction policy.

With no LangSmith key, custom and native tracing for a chat request are disabled. Setting
`LANGSMITH_TRACING=false` disables tracing without changing the application. SDK sampling uses
`LANGSMITH_TRACING_SAMPLING_RATE` (0 to 1). Shutdown drains the graph tracer and flushes provider spans.

## See traces in the terminal

`scripts/show_traces.py` reads the traces back with your key and prints each chat turn as a tree
of steps with time, tokens, cost and errors, so you do not need to open the LangSmith site.
It only reads; the key needs read access.

```bash
uv run --env-file .env python -m scripts.show_traces              # last 5 chat turns
uv run --env-file .env python -m scripts.show_traces --limit 20
uv run --env-file .env python -m scripts.show_traces --thread <thread_id>
uv run --env-file .env python -m scripts.show_traces --errors     # only turns where a step failed
uv run --env-file .env python -m scripts.show_traces --details    # short input and output text
```

The text shown is the redacted copy LangSmith holds, not the original.

## Verify without writing student records

```powershell
uv run --env-file .env python -m scripts.try_tracing
```

This runs two synthetic Profile turns with in-memory checkpoints and real provider calls. If Sarvam
is configured, it also generates/transcribes a short synthetic clip and translates a sentence. Calls
may incur provider charges. The script flushes traces, resolves `kabbil`'s Local environment, queries
the runs by trace ID and prints the matching run names and conversation ID.

Unit tests use local trace trees and mock provider responses; no real keys or external service calls
are needed. Run the normal server checks:

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -q
uv run python -m scripts.export_openapi --check
```

Troubleshooting: confirm the backend loaded `.env`, the exact agent ID is `kabbil`, the environment
is `local`, and the key belongs to the US endpoint/workspace. A write-only tracing key can submit
runs, but querying them from the verification script requires a key with read access. Traces are
asynchronous; allow a few seconds and flush before ending console scripts. LangSmith retention is
separate from MongoDB; deleting a Kaabil profile does not delete traces already submitted.

References: [custom instrumentation](https://docs.langchain.com/langsmith/annotate-code),
[agent addressing](https://docs.langchain.com/langsmith/log-traces-to-agent),
[LLM usage](https://docs.langchain.com/langsmith/log-llm-trace),
[threads](https://docs.langchain.com/langsmith/threads),
[sensitive data](https://docs.langchain.com/langsmith/mask-inputs-outputs).
