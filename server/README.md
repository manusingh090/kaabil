# Kaabil server

FastAPI backend, layered as controller, service, repository. Right now it holds the **schemas** and the **API contract**: every endpoint is declared and answers `501 not_implemented` until it is built. Nothing returns made-up data.

## Layout: controller, service, repository

```
kaabil/
  main.py          starts the app and mounts every controller
  controllers/     HTTP only: read the request, check the role, call one service, return a DTO
  services/        business logic; calls repositories and integrations, turns models into DTOs
  repositories/    the only code that talks to MongoDB; takes and returns models
  models/          what MongoDB stores: one class per collection, with its indexes
  dto/             request and response bodies the app sends and receives
  shared/          types every layer uses (languages, rupees, facts, profile fields, Kaabil Card...)
  integrations/    outside systems: sarvam.py (voice), and DRAFT agent contracts (graph/, agents/)
  core/            errors, login token, who may call an endpoint
  vector/          Atlas vector search index definitions
```

A request goes controller, then service, then repository, then MongoDB, and the answer comes back the same way. `tests/test_layers.py` fails if a layer imports one it may not:

| Layer | May import |
|---|---|
| controllers | services, dto, core, shared |
| services | repositories, models, dto, integrations, core, shared, vector |
| repositories | models, core, shared, vector |
| dto, models, integrations | shared only |

`services/` and `repositories/` fill up as each feature is built; the student profile is first (`profile_service.py`, `profile_repository.py`).

## Who uses what

| You work on | Use | Where |
|---|---|---|
| Flutter app | the API contract | [`openapi.json`](openapi.json) (generated); bodies in `kaabil/dto/` |
| LangGraph agents | graph state, Decider keys, agent outputs (draft, yours to change) | `kaabil/integrations/graph/`, `kaabil/integrations/agents/` |
| Voice | speech to text, translation, text to speech through Sarvam | `kaabil/services/voice_service.py`, `kaabil/integrations/sarvam.py` |
| MongoDB | one model per collection, with its indexes | `kaabil/models/` (`ALL_DOCUMENTS` lists all 26) |
| Vector search | Atlas vector index definitions (BGE-M3, 1024 dims) | `kaabil/vector/indexes.json` |
| Anything | shared types | `kaabil/shared/common.py`, `kaabil/shared/domain.py` |

## Database and login

- **MongoDB** runs locally in Docker: `docker compose up -d` (from `server/`). The app connects at startup (`MONGO_URL`, `MONGO_DB`) and creates every collection's indexes.
- **Login while prototyping:** `POST /auth/verify` with any Indian phone and the fixed code `1234` (`DEV_OTP`). No SMS is sent.
  - A phone with an account logs in with that account's role, so a teacher's phone sees the teacher view.
  - A new phone becomes a student.
  - Give phones their roles with `uv run --env-file .env python -m scripts.seed_users scripts/seed_users.example.json` (safe to re-run).
- The answer has `access_token` (a 72 h JWT). Send it as `Authorization: Bearer <token>`; the role is re-read from the database on every call.
- Working now: `POST /auth/otp`, `POST /auth/verify`, `GET/PATCH /me`, `POST /me/consent`. The rest still answer 501.
- `ENV=prod` refuses the fixed code, the development `JWT_SECRET` (and any under 32 characters) and the development `PHONE_SALT`.

## Voice (Sarvam)

Voice runs inside the server through Sarvam's API; there is no separate voice service.

| Step | Sarvam model | Where |
|---|---|---|
| Speech to text, in the student's language | `saaras:v4` (at most 30 s per clip) | `VoiceService.hear()` |
| Translate to simple English for the agents, and the reply back | `sarvam-translate:v1` | `hear()`, `say()` |
| Text to speech | `bulbul:v3`, speaker `shubh` | `VoiceService.say()` |

- English speakers skip translation. Scheme names are locked before translating (`services/glossary.py`), and numbers are turned into words before speaking (`services/numwords.py`, from Nikunj's prototype).
- The app should record at most 30 seconds per answer; longer WAV clips are refused before calling Sarvam.
- Setup: `cp .env.example .env`, put your key in `SARVAM_API_KEY`. Without a key the server still starts; voice is just off.
- Try it: `uv run --env-file .env python -m scripts.try_voice --audio answer.wav --lang hi` (writes the spoken reply to `reply.wav`).
- Not wired into `POST /chat/turn` yet; that comes with MongoDB and the agents.

## Reading the contract

- **Who may call an endpoint:** `x-roles` on each operation (`public` = no token). Others need `Authorization: Bearer <token>` from `POST /auth/verify`.
- **Errors:** always `{"error": {"code": "...", "message": "..."}}`; request validation errors use FastAPI's 422 shape.
- **One chat endpoint for the three student workflows:** `POST /chat/turn` (multipart: form fields plus an optional `audio` file). The reply comes back in the response. Sending the same `message_id` again returns the stored reply, so the offline queue can retry safely. The `stage` field tells the app which screen to show; see [docs/PROFILE_FLOW.md](../docs/PROFILE_FLOW.md).
- **Uploads:** chat audio and mission photos are multipart. Mission photo details go in the `meta` form field as JSON.

## Conventions

- Money is whole rupees (`int`). Cost and income are always ranges with a source and a date.
- Ids: user records use MongoDB ObjectIds as 24-character hex strings; catalog records use slugs (`central_sector_scholarship`).
- Amounts, dates and links come from MongoDB, never from an LLM. Agent output models have no fields for them.
- Scheme links must be official `https` `.gov.in` or `.nic.in` addresses (`OfficialUrl`).
- Unknown fields are rejected everywhere (`extra="forbid"`), so typos fail loudly.
- No response includes a phone number or phone hash.

## Commands

Run from `server/`. Needs [uv](https://docs.astral.sh/uv/); it installs Python 3.12 if missing.

```bash
uv sync                                        # create .venv with Python 3.12 and all packages
uv run ruff check . && uv run ruff format --check .   # lint
uv run mypy                                    # strict type check
docker compose up -d                           # local MongoDB (tests that need it skip when it is down)
uv run --env-file .env uvicorn kaabil.main:app --reload   # run the API: http://localhost:8000/docs
uv run pytest -q                               # tests (warnings are errors)
uv run --env-file .env python -m scripts.seed_users scripts/seed_users.example.json   # roles for test phones
uv run python -m scripts.export_openapi        # regenerate openapi.json after changing an endpoint or schema
uv run python -m scripts.export_openapi --check   # CI: fails if openapi.json is stale
```

## Changing the contract

1. Change the DTO in `kaabil/dto/` (or a shared type in `kaabil/shared/`) or the endpoint in `kaabil/controllers/`.
2. Run `uv run python -m scripts.export_openapi` and commit `openapi.json` with the change.
3. A new endpoint needs `openapi_extra=roles(...)`; tests fail without it.
4. Tell the people who use that part (see the table above).
