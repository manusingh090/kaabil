# Kaabil: team instructions for Claude Code

Shared project memory for **Team Cache Me**. It is committed, so every teammate's Claude starts from the same facts. Personal preferences go in `CLAUDE.local.md` (gitignored).

## Project context

The project itself (problem, solution, agents, guardrails, tech choices, team decisions, open questions) is in `docs/KAABIL.md`, loaded here:

@docs/KAABIL.md

Other docs:
- `docs/PROFILE_FLOW.md`: draft profile-building flow (screens, one turn end to end, LangGraph graph, saved state). Read it when working on the profile or the Guide.
- `server/kaabil/integrations/README.md`: **read first before working on any agent.** How the agents run on LangGraph + LangChain, models through OpenRouter only (switch by setting), rules every agent follows, pitfalls; `integrations/agents/<name>.md` has each agent's notes. Update them in the same commit as any agent change.
- `docs/architecture.md`: system and agent diagrams from the Round 2 deck.
- `docs/demo_script.md`: the 5-step demo.

## Repo layout

```
CLAUDE.md, CLAUDE.local.md.example, README.md, LICENSE (Apache 2.0)
docs/                          KAABIL.md (source of truth), PROFILE_FLOW.md, architecture.md, demo_script.md, images/
server/                        backend (FastAPI + MongoDB), controller / service / repository; see server/README.md
  kaabil/controllers/          HTTP only, one file per area; each endpoint answers 501 until built
  kaabil/services/             business logic (filled as each feature is built)
  kaabil/repositories/         MongoDB access, the only layer that touches the database
  kaabil/models/               26 MongoDB collections + indexes    kaabil/dto/   request/response bodies
  kaabil/shared/               types every layer uses (languages, rupees, facts, profile fields, Kaabil Card...)
  kaabil/integrations/         sarvam.py (voice API client); llm.py (OpenRouter models); DRAFT graph/ + agents/ contracts and notes (README.md)
  kaabil/core/                 errors, login token, roles          kaabil/vector/   Atlas vector indexes
  openapi.json                 GENERATED contract (scripts/export_openapi.py); never edit by hand
voice_models&profiler_agent/   Nikunj's standalone prototype: on-device speech benchmarks + a Profile Agent + a Career Agent (career/; see its README)
app/, partner_web/, packages/kaabil_core/   OLD Flutter app, portal and shared Dart package (earlier PoC); to be rebuilt
data/                          OLD starter data (earlier PoC); to be replaced
.github/                       CI (claude-md check, server lint/types/tests/contract, Dart/Flutter checks on the OLD apps)
.claude/hooks/                 SessionStart script: warns when CLAUDE.md on origin/main is newer
```

Anything marked OLD follows the earlier plan (SQL database, faster-whisper + BHASHINI, Hindi module names like Kahani / Haq / Career GPS, 3 + 2 careers). Don't build on it; `docs/KAABIL.md` wins.

## Commands (server)

Run from `server/` with [uv](https://docs.astral.sh/uv/) (Python 3.12):

```bash
uv sync                                          # .venv with all packages
uv run ruff check . && uv run ruff format --check .
uv run mypy                                      # strict
docker compose up -d                             # local MongoDB, needed by the database tests
uv run --env-file .env uvicorn kaabil.main:app --reload   # run the API at http://localhost:8000/docs
uv run pytest -q                                 # warnings are errors
uv run --env-file .env python -m scripts.seed_users scripts/seed_users.example.json   # give test phones their roles
uv run python -m scripts.export_openapi          # regenerate openapi.json after any schema or endpoint change
uv run --env-file .env python -m scripts.try_voice --audio a.wav --lang hi   # try voice live (needs SARVAM_API_KEY)
```

Server rules:
- Layers: controllers call services, services call repositories, repositories talk to MongoDB. Controllers never
  import repositories or models; DTOs and models only use `shared/`. `tests/test_layers.py` enforces this.
- Change a DTO or endpoint, then regenerate `server/openapi.json` in the same commit (a test fails if it is stale).
- Every endpoint declares who may call it with `openapi_extra=roles(...)`.
- Amounts, dates and links come from MongoDB, never from an LLM.
- When you add a dependency, note it in the change log below.
- Secrets live in `server/.env` (git-ignored); `server/.env.example` lists every setting.

## Two CLAUDE.md files

| File | Committed? | What goes in it |
|---|---|---|
| `CLAUDE.md` (this file) | Yes | Facts and rules every member's Claude must share |
| `CLAUDE.local.md` | No | Your name and git author, your area, local paths, personal preferences |

- Set yours up once: `cp CLAUDE.local.md.example CLAUDE.local.md`.
- If they conflict on a project fact, this file (and `docs/KAABIL.md`) wins.
- Git identity is personal. Never commit under another member's name.

## Keeping this file in sync

- Any structural change updates this file in the same commit: a top-level folder added, removed or renamed; the API contract, data model or a dependency changes; a build, test or run command changes; a team decision changes.
- Project facts and decisions go in `docs/KAABIL.md`; repo layout, commands and working rules go here.
- CI's `claude-md` job fails when a push or PR touches structural paths without touching `CLAUDE.md`. If no update is needed, put `[skip claude-md]` in a commit message.
- Run `git pull` before a Claude session, and restart Claude after a pull that changed `CLAUDE.md`.

## Git workflow

- `main` must stay green. Bigger or shared changes go through a branch and a PR.
- Before pushing, fetch. If `main` moved, merge `origin/main` into your branch, rerun the checks, then push. Never force-push `main`.
- Commit messages: conventional prefix (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`), imperative subject under about 70 characters, body says what and why.
- Never commit: `.env` files, keys or keystores, model weights, local databases, `CLAUDE.local.md`, `.claude/settings.local.json`.

## Change log

Newest first.

- 2026-11-19: LangGraph phase 0 (Nikunj): `integrations/llm.py` (LangChain chat models, all through OpenRouter, fallbacks, structured output, usage and cost), `LLMSettings` in `core/config.py` (`KAABIL_LLM_<ROLE>`, `_FALLBACK`, `_REASONING`), `services/agent_models.py`, `integrations/README.md` and one `agents/<name>.md` per agent (built and planned). New dependencies: langgraph, langchain-core, langchain-openai, langgraph-checkpoint-mongodb.

- 2026-11-18: MongoDB and prototype login (Jagdeep Singh): `server/docker-compose.yml` (mongo:8), `repositories/mongo.py` and `user_repository.py`, indexes created at startup. Login is a phone plus the fixed code `1234` (`DEV_OTP`); a known phone keeps its role, a new phone is a student; roles set with `scripts/seed_users.py`. JWT tokens; `/auth/otp`, `/auth/verify`, `GET/PATCH /me`, `/me/consent` work. Users store `phone_hash` and `phone_last4`; `otp_codes` dropped. CI's server job runs a MongoDB service. New dependencies: pymongo, pyjwt, uvicorn (runs the API).
- 2026-11-18: Voice inside the server through Sarvam (Jagdeep Singh): `integrations/sarvam.py` (saaras:v4 speech to text, sarvam-translate:v1, bulbul:v3 text to speech), `services/voice_service.py` (hear, say), scheme-name lock and number words (from Nikunj's prototype), `scripts/try_voice.py`, `server/.env.example`. The draft separate voice-service contract (`integrations/voice.py`) is removed. New dependency: httpx.
- 2026-11-17: Server layered as controller / service / repository (Jagdeep Singh): `routes/` is now `controllers/`, `schemas/db` is `models/`, `schemas/api` is `dto/`, `schemas/common.py` and `domain.py` are in `shared/`, the agent and voice drafts are in `integrations/`, errors and roles in `core/http.py`. New empty `services/` and `repositories/`. A test enforces which layer may import which. API contract unchanged.
- 2026-11-17: New backend schemas (Jagdeep Singh) in `server/`: shared types, 26 MongoDB collections with indexes, draft LangGraph state and agent outputs, draft voice contract, API models and 55 endpoint signatures (501 until built), Atlas vector indexes, generated `server/openapi.json`. Python 3.12 via uv; packages fastapi, pydantic, python-multipart, and pytest, ruff, mypy for checks. CI `server` job is back (lint, types, tests, contract check).
- 2026-11-17: Removed the earlier PoC backend (`server/`, 19 routers on SQLAlchemy) and `infra/` (Supabase migrations, Metabase, old `openapi.yaml`, docker-compose). Dropped the server CI job until the new backend has tests; the `claude-md` check now watches `server/openapi.yaml`, `server/pyproject.toml` and `server/.env.example`.
- 2026-11-17: Docs reset to the new approach (Jagdeep Singh). Removed the earlier PoC docs (checklist, server design, AI and voice plan, AI setup, API notes, field test, rules spec). Added `docs/KAABIL.md` as the source of truth, `docs/PROFILE_FLOW.md`, the deck's diagrams, a new demo script and README. Rewrote this file; old code is marked OLD.
