# Guide and Profile through OpenRouter

The first student workflow is implemented. The Guide uses OpenRouter's **Decisions API** with Perplexity Decider Flash. The Profile Agent uses **structured chat completions** with an open LLM. Both clients use the same `OPENROUTER_API_KEY`.

## Start locally

From `server/` (macOS or Linux shell; on Windows PowerShell use `Copy-Item .env.example .env` for the copy):

```bash
uv sync --locked
[ -f .env ] || cp .env.example .env
```

Put your key in `.env`:

```dotenv
OPENROUTER_API_KEY=your-key-here
```

The default models are `~perplexity/pplx-decider-flash-latest`, `nvidia/nemotron-3.5-super-vl`, and `qwen/qwen3-30b-a3b-instruct-2507` as the Profile fallback. Change `OPENROUTER_DECIDER_MODEL`, `OPENROUTER_PROFILE_MODEL`, or `OPENROUTER_FALLBACK_MODEL` to select other supported models. An empty fallback disables it. Available Perplexity versions can be checked at `https://openrouter.ai/api/v1/models?output_modalities=decisions`; the Profile model needs `structured_outputs` support.

Start local MongoDB and the API:

```bash
docker compose up -d
uv run --env-file .env uvicorn kaabil.main:app --reload
```

Open `http://localhost:8000/docs`. Login and health remain available without an OpenRouter key; chat returns a clear 503 until the key is set. MongoDB is required by the HTTP server.

For an English console experiment without MongoDB or FastAPI:

```bash
uv run --env-file .env python -m scripts.try_profile
```

The console keeps its profile in memory. Use `/chat/turn` to persist a confirmed profile and queue a teacher check.

## Try a complete profile through the API

1. Call `POST /auth/verify` with `{"phone":"+919800000001","code":"1234","lang":"en"}`. This is the existing development login. Copy `access_token` into Swagger's **Authorize** dialog.
2. Call `POST /chat/turn` with flat form fields: `message_id` (a fresh UUID), `lang=en`, `action=start`, `button=profile`. Leave `thread_id`, `text`, and `audio` empty. The response has the new `thread_id`, `stage=interview`, and the studies question ("which class or course are you in, and in which district and state?") with progress `0/5`: it is asked once, before the five questions, and not counted.
3. Keep that `thread_id`. Answer the studies question ("I am in B.Com second year in Satara, Maharashtra"); progress becomes `1/5` with the first profile question. Then send a new `message_id`, `lang=en`, `action=answer`, and `text`: "I help my father on the farm, repair phones, and enjoy electronics." One answer can fill several profile fields.
4. Continue answering with a fresh `message_id` each time. The graph asks about the first missing field. It moves to `stage=readback` when the topics are covered or five questions have been asked.
5. To correct the read-back, send `action=change` and the correction in `text`. To confirm it, send `action=agree` without an answer. A spoken/typed agreement can also be judged by the Decider; a missing/refused decision never confirms a profile.
6. Confirmation returns `stage=saved` and the Kaabil Card. `GET /profile/me` reads the persisted profile with `status=waiting_teacher`. The card is shareable straight away at `GET /cards/{share_code}` (no login) with `verified: false`; it shows `verified: true` once teacher verification (a later feature) checks it.
7. The student can change class or course and place with `PUT /profile/me/studies`, and the five fields with `PATCH /profile/me` (the card is rebuilt, keeps its share code, and waits for the teacher again) or remove everything with `DELETE /profile/me` (profile, card, threads, messages and saved graph state).

Typed Hindi (`lang=hi`) and Marathi (`lang=mr`) work with just OpenRouter. The service translates input to English and translates the approved reply/read-back back at the edges. English skips translation. With `SARVAM_API_KEY`, the existing Sarvam integration handles audio input, translation and speech output; each returned audio link expires after five minutes. Audio uploads are limited to 4 MB and WAV clips to 30 seconds. A speech-output failure returns text instead.

## Graph behavior

```mermaid
flowchart TD
    Start[Student message or button] --> Guide[Guide / Perplexity Decisions]
    Guide -->|distress above threshold| Alert[Stop and queue class teacher alert]
    Guide -->|active Profile / Profile button / confident route| Profile[Profile Agent / structured LLM]
    Guide -->|unclear| Choose[Ask which workflow]
    Guide -->|Career or Eligibility| Later[Explain workflow is being built]
    Profile --> End[Return reply and checkpoint]
    Alert --> End
    Choose --> End
    Later --> End
```

The graph runs once per message, with the same `thread_id` between turns. It uses ordinary nodes and conditional edges; there is no `interrupt()` conversation loop. Empty button/control turns need no Decider call. Message turns batch the relevant `noul`/`choice` questions into one Decisions request.

Routing priority is distress, an active workflow, an explicit button, a confident route, then clarification. The thresholds in `graph/decider.py` are starting values and need real student evaluation. Missing, refused or malformed answers remain `None`.

The Profile Agent receives only the current English message and relevant profile context. It has no database, arbitrary tool-execution or outbound-contact capability. Each extraction must cite a quote present in the current message; unsupported updates are discarded. This is a grounding check, not a proof that an LLM interpreted the quote correctly. Code applies updates, chooses the next missing topic, re-asks unclear answers once, and enforces five questions. An answer counts as unclear only when the Decider scores `clear_answer` at 0.5 or below **and** scores none of the five topics (`has_daily_life` ... `has_proud_moment`) above 0.5; in live tests short good answers scored about 0.5 on clarity but 0.9 on their topic. Code assembles read-back from accepted facts, and confirmation is required before writing the profile. Corrections preserve unmentioned fields. The studies answer goes through its own small model call (`StudiesOut`); code keeps only values backed by an exact quote and in range (school classes 9 to 12, years 1 to 6, short place names), never guesses, re-asks once if nothing usable came back, and reads them back first ("You are studying B.Com, year 2 in Satara, Maharashtra."). Confirmed, they are stored as facts (`course_level`, `class_level`, `course_name`, `year_of_study`, `district`, `state`); a redo without them keeps the earlier ones. Interview tests about the five questions turn the studies question off (`tests/conftest.py`); tests marked `studies` run it.

## Persistence and retries

- `GRAPH_CHECKPOINTER=mongo` is the default. The MongoDB saver owns `graph_checkpoints` and `graph_checkpoint_writes`, alongside the six application collections. Checkpoints contain plain values and persist across app restarts.
- `GRAPH_CHECKPOINTER=memory` is available for temporary experiments and is refused in production.
- Conversation ownership is checked before checkpoint access. The caller cannot submit profile work, routing decisions, or a different student ID through the chat form.
- MongoDB leases allow one in-flight message per thread, including across workers. A concurrent request gets 409 and can retry.
- Retrying an identical message returns its cached response with `replayed=true`. A changed payload with the same `message_id` gets 409. A lost first response does not create a second conversation.
- Failed graph nodes resume from their saved step. If localization/delivery failed after the graph completed, retrying reuses that result. Finish the pending message before sending another answer.
- `CHAT_TIMEOUT_S` bounds the whole processing step. Profile writes and teacher alerts are idempotent, including after a crash between graph completion and response storage.
- Distress closes the thread and queues an alert when the student has a linked class. The reply asks for a trusted adult and does not claim a teacher was contacted when there is no class.

Phone/email/Aadhaar-like details and the known account name are redacted before model context and message storage. This small prototype filter does not implement the planned general Presidio or Granite Guardian integrations.

Provider requests have bounded retries. The Profile model falls back on transport/provider errors or invalid structured output; refusals, authentication failures, and insufficient-credit errors are not routed to another model. Provider error bodies and API keys are not returned or logged.

Structured calls disable optional reasoning for the default Nemotron model so short extractions and corrections leave enough output budget for validated JSON. Other models, including the Qwen fallback, receive only their existing supported parameters.

## Files and tests

- `kaabil/integrations/openrouter.py`: Decisions and strict structured-completion HTTP clients.
- `kaabil/integrations/graph/runtime.py`: compiled Guide/Profile graph.
- `kaabil/integrations/agents/profile_runtime.py`: profile interview, evidence checks and correction logic.
- `kaabil/services/chat_service.py`: authenticated turn orchestration, localization and result commits.
- `kaabil/repositories/`: checkpoints, leases, cached messages, profile writes and teacher alerts.
- `kaabil/controllers/chat.py`: flat form parsing and signed audio playback.
- `.env.example`: keys, models, timeout and checkpoint settings.

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -q
uv run python -m scripts.export_openapi --check
```

Tests use explicit fake model outputs and HTTP mock transports. Integration tests exercise the real graph, HTTP auth, MongoDB checkpoint restart, duplicate requests, leases, confirmation, redaction, localization and signed audio. They do not spend API credits or establish real-model extraction/routing accuracy. Run a live smoke test after adding your key.

Career, Eligibility, Proof Checker, Connector, Teacher Helper and Data Updater remain draft contracts. Their future integrations can reuse the OpenRouter client and graph state.
