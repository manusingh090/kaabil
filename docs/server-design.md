# Kaabil server design

Author: manusingh 090. Scope: `server/` (FastAPI). This doc implements plan v2 sections 3–6 and records every deviation from the plan.

## Goals

1. **Every plan endpoint works end to end on a laptop with no external keys**, so app and portal work never blocks on accounts.
2. **External services sit behind one interface each.** Real adapters are switched on by `.env`; dev and tests use local or mock providers.
3. **The plan's trust rules are enforced in code, not by convention:** rules decide, the LLM explains, answers are grounded, PII is stripped, and minors never see mentor phones.
4. **One schema source.** SQLAlchemy models generate the Supabase SQL migration, and FastAPI generates `infra/openapi.yaml`.

## Layers

```
routers/    HTTP only: parse request, check role, call a service, shape response. No business logic.
services/   Business logic, pure where possible (rules, scoring, grounding, pii, skill_tagger are I/O-free).
providers   External adapters (LLM, ASR/TTS, storage, payments, payouts, SMS, WhatsApp, OTP, embeddings, VC signer),
            built once per app from Settings in app/providers.py and reached via request.app.state.providers.
models/     SQLAlchemy 2.0 ORM (portable: SQLite for tests and dev, Postgres/Supabase for deploy).
schemas/    Pydantic request/response models (these define the OpenAPI contract).
core/       config-independent plumbing: errors, security (JWT, phone hashing, field encryption), deps, roles.
```

Tests swap any provider with `app.state.providers.<name> = stub`. There are no monkeypatched globals.

## Key decisions

| Decision | Why |
|---|---|
| Sync SQLAlchemy sessions, one per request (`get_db`) | Simpler than async for a 5-day PoC. FastAPI runs sync routes in a threadpool. |
| Portable column types (JSON becomes JSONB on Postgres, `Uuid`, lists as JSON) | The same models run on SQLite (tests) and Supabase (deploy). |
| **Embeddings stored as JSON and cosine computed in Python** (plan: pgvector) | 150 careers make an in-memory scan sub-millisecond. pgvector can come later without an API change. |
| **Server issues its own JWT** after the OTP provider verifies the code (Supabase OTP in prod, fixed `123456` in dev) | Roles, user ids and expiry stay under our control, and app/portal use one auth scheme. |
| `complete_json(task, prompt, schema)` takes a **Pydantic model**, not a dict schema | Validation and the JSON schema sent to the model come from one type. |
| Every AI feature has a **deterministic fallback** (skill tagger, template answers, Kahani question bank, rule-based lesson split), used when `LLM_PROVIDER=fake` or the LLM fails | The demo never dead-ends. Tests run offline. The plan's "cached demo answers" become a property of the system. |
| **AI provider** per `docs/ai_voice_plan.md`: `LLM_PROVIDER = fake \| local \| groq`. local (Ollama/vLLM) and groq share one OpenAI-compatible client | Switching models is one setting. fake is the deterministic fallback path. |
| **Speech-to-text** per `docs/ai_voice_plan.md`: `ASR_PROVIDER = local \| groq \| bhashini`. local is faster-whisper in-process (optional `server[asr]`, loaded lazily). The chosen provider runs first and the others act as backups when configured | Matches the voice plan. The server still starts without the heavy model installed. |
| `POST /kahani/next` validates the AI's question: it must target a missing checklist topic, be short, and not touch caste, religion or money (whole-word filter, Hindi and English) | The voice plan's safety rules for adaptive questions, enforced in code. |
| PII stripping happens inside `complete_json` | Enforced centrally, so no call site can forget it. |
| Mentor phone lives in `users.phone_enc` (Fernet-encrypted) for all roles; no response schema exposes it | One place to protect. Covers SMS reminders for students too. |
| Unknown age counts as a minor | Payouts are the risky direction: no dob means credits only. |
| `events.status` + `events.error` added | A rejected event is still recorded once, so retries are duplicates, not repeats. |
| Payments in mock mode capture instantly; RazorpayX payouts raise until configured | Matches the plan's pre-work decision (`PAYOUT_PROVIDER=mock`). |
| BHASHINI adapter follows the public ULCA pipeline API but is **not yet verified against a live key** | Workstream C verifies it on day 1. The default is local faster-whisper. |
| Audio chunking (30 s) is not implemented in this pass | Needs ffmpeg/pydub. Whisper takes files up to its size limit meanwhile. Tracked in the checklist. |

## Request flow examples

- **Know me (Kahani):** the phone posts each answer (audio or text) plus the history to `POST /kahani/next`.
  - The server transcribes the audio and works out which topics are covered.
  - The AI writes the next question; if it is invalid or the AI is unavailable, a question comes from `prompts/kahani_questions.json`.
  - The server returns text and stops (`done`) when the checklist is covered or after 8 turns.
  - The app then calls `POST /profile/extract` with the transcripts to build the Kaabil Card.
- **Find money:** `POST /eligibility/check` merges stored profile facts with request facts, runs `rules.evaluate_rule` per scheme, and returns eligible / maybe (+ `ask_fact`) / no, with deterministic reasons, documents, deadline and source.
- **Gaon Mission:** a partner calls `POST /missions`. The student calls `POST /missions/{id}/attempts`, or sends `mission_attempt.created` through `/sync/events`; both use the same service function. The teacher calls `POST /attempts/{id}/approve`, which signs an Ed25519 VC, then credits the wallet (minor) or pays out (adult).
- **Door Opener:** the teacher calls `POST /mentors/invite`, which creates the mentor user, thread and join code. The mentor verifies by OTP. The mentor's WhatsApp `JOIN <code>` opens the 24 h window, and inbound text/voice lands in the thread through `/webhooks/whatsapp` (signature checked).
- **Teacher earns:** `POST /modules` → `/modules/{id}/process` (background: ASR if needed → lessons + quiz via LLM or fallback → Marathi translation via BHASHINI or LLM) → `/publish` → `/buy` (Razorpay order, or instant mock) → `/webhooks/razorpay` marks the purchase paid.

## Error model

Errors look like `{"error": {"code": "...", "message": "..."}}`, using HTTP 400/401/403/404/409/422/503. Request validation keeps FastAPI's 422 shape. An external service being down returns 503 `provider_unavailable`.

## Security checklist

- JWT HS256 signed with `JWT_SECRET`. Prod startup fails if dev defaults are still set.
- Phones are stored only as an HMAC hash (lookup) and a Fernet ciphertext (sending).
- Webhooks are signature-verified: Razorpay with HMAC-SHA256, WhatsApp with `X-Hub-Signature-256`.
- Local upload URLs are HMAC-signed with an expiry. Storage keys are sanitized.
- Audit log entries cover consent, approvals, credentials, payouts, mentor invites, admin reviews and reminders.

## Running

```bash
pip install -e "server[dev]"
cd server && python -m scripts.seed            # load data/ into the dev DB
uvicorn app.main:app --reload --app-dir server  # http://localhost:8000/docs
pytest server/tests
python -m scripts.export_openapi                # regenerate infra/openapi.yaml
python -m scripts.gen_schema_sql                # regenerate infra/supabase/migrations/0001_init.sql
```
