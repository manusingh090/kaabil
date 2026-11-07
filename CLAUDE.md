# Kaabil: team instructions for Claude Code

Shared by all 5 members of Team Cache Me. Committed to the repo, so every teammate's Claude reads the same rules.
Personal preferences go in `CLAUDE.local.md` instead (see "Two CLAUDE.md files" below).

Kaabil is a voice-first career, scholarship and earning companion for rural students (Citi India Hackathon, 5-day PoC).
The plan of record is `Kaabil_PoC_Plan_v2.pdf`, and progress is tracked in `docs/CHECKLIST.md`.

## Two CLAUDE.md files

| File | Committed? | Who edits | What goes in it |
|---|---|---|---|
| `CLAUDE.md` (this file) | Yes | Anyone, through a reviewed commit | Facts and rules every member's Claude must share: layout, commands, contracts, conventions |
| `CLAUDE.local.md` | No (gitignored) | Each member, for themselves | Your name and git author, your workstream, local paths, personal preferences |

- To set up your personal file, run `cp CLAUDE.local.md.example CLAUDE.local.md` and fill it in.
- If the two files conflict on a project fact, this file wins.
- `CLAUDE.local.md` may only add personal preferences. It never overrides team rules.

## Keeping this file in sync (mandatory)

**Any major or structural change updates this file in the same commit.** Triggers:

- A top-level folder, package or app is added, removed or renamed.
- The API contract changes (`infra/openapi.yaml`), or the contract freeze is lifted.
- The data model changes (`infra/supabase/migrations/`) in a way other workstreams depend on.
- A rule evaluator semantic changes (`rules/SPEC.md`).
- A new external service, key or dependency with architectural weight is added (`pubspec.yaml`, `pyproject.toml`, `docker-compose.yml`, `.env.example`).
- A build, test or run command changes, or a CI job is added or changed.
- A workstream owner or a team rule changes.

When you make one of these changes:
1. Edit the affected section below, and add a line to "Change log" at the bottom.
2. Commit it together with the change.
3. CI enforces this: a commit touching those paths without `CLAUDE.md` fails the `claude-md` job. If the change truly needs no update, put `[skip claude-md]` in the commit message.

**Every member syncs:**
- Run `git pull` before starting a Claude session, and restart Claude after a pull that changed `CLAUDE.md`. Claude reads this file only at session start.
- The SessionStart hook (`.claude/hooks/claude-md-sync-check.sh`, registered in `.claude/settings.json`) checks `origin/main` at session start. It warns when the team `CLAUDE.md` has moved ahead of your checkout, or when you have no `CLAUDE.local.md`. If Claude relays that warning, pull and restart.

## Repo layout

```
packages/kaabil_core/  pure Dart: models, API client, rules.dart. NO Flutter or platform plugins (must compile for web)
app/                   Flutter Android app (student + teacher). lib/features/<module>, lib/platform/{db,sync,voice,hub}
partner_web/           Flutter web partner portal. Depends ONLY on kaabil_core
server/                FastAPI (design: docs/server-design.md)
  app/routers/         19 thin routers: parse, check role, call a service, commit. No business logic here
  app/services/        business logic + external adapters (llm, asr_local, asr_fallback, bhashini, storage, payments, messaging, otp)
  app/models/          SQLAlchemy 2.0 models (portable: SQLite for tests/dev, Postgres on Supabase)
  app/schemas/         Pydantic request/response models: these DEFINE infra/openapi.yaml
  app/providers.py     builds every external adapter from Settings; tests swap app.state.providers.<name>
  app/prompts/         LLM prompt templates (shipped in content packs)
  scripts/             seed, demo_reset, export_openapi, gen_schema_sql
  tests/               pytest on in-memory SQLite, no external keys; synthetic catalog in conftest.py
rules/                 SPEC.md for the three-valued evaluator + test_vectors/
data/                  schemes.json, careers/courses/exams/listings/skills CSVs, gold_profiles, maybe_cases, missions
infra/                 docker-compose.yml, openapi.yaml (THE contract), .env.example, supabase/migrations, metabase
docs/                  CHECKLIST.md, architecture, api, demo_script, field_test_results, ai_voice_plan
```

## Commands

Flutter 3.47.x stable, Dart 3.13, Python 3.11.

```bash
pip install -e "server[dev]" && pytest server/tests                     # backend tests
cd server && python -m scripts.seed --demo                                 # load data/ + synthetic demo district
cd server && uvicorn app.main:app --reload                                 # http://localhost:8000/docs
cd server && python -m scripts.demo_reset --beat N                         # reset DB to the start of demo beat N
cd server && python -m scripts.export_openapi                              # regenerate infra/openapi.yaml
cd server && python -m scripts.gen_schema_sql                              # regenerate infra/supabase/migrations/0001_init.sql
cd packages/kaabil_core && dart pub get && dart analyze && dart test       # shared Dart core
cd app && flutter pub get && flutter analyze && flutter test && flutter run
cd partner_web && flutter pub get && flutter analyze && flutter test && flutter run -d chrome
docker compose -f infra/docker-compose.yml up --build                      # api :8000 (/docs), metabase :3000
```

CI (`.github/workflows/ci.yml`) runs all of the above checks plus the `claude-md` sync check. Merge to `main` only when CI is green.

## Architecture rules (do not break)

- **Rules decide, the LLM explains.** Eligibility comes only from JSON Logic in `data/schemes.json`, evaluated per `rules/SPEC.md`. The Python (`server/app/services/rules.py`) and Dart (`packages/kaabil_core/lib/rules.dart`) evaluators must agree on every test vector.
- **Grounded only.** LLM output is a list of sentences with `cites: [ids]`. Drop uncited sentences. If nothing survives, answer "Abhi pata nahi, apne teacher se poochhte hain".
- **One LLM interface:** `services/llm.py: complete_json(task, prompt, schema)`. The model comes from `.env`, and every call is cached by `sha256(task + prompt)`. Never call Groq directly from routers.
- **Idempotent sync:** every event has a UUID, and the server upserts. Hub relay and direct sync must never duplicate.
- **Hotspot hub:** discover it via nsd (`_kaabil._tcp`) only, and never hard-code an IP. Run it as a foreground service. Bind the student client to the Wi-Fi network.
- **Embeddings:** career vectors are precomputed and profile vectors are computed once on save. Never embed at request time.
- **Payments:** go through `payments.py` only. Use test modes only. `PAYOUT_PROVIDER` is `mock` unless RazorpayX is confirmed.

- **Every AI feature has a deterministic fallback** that runs when `LLM_PROVIDER=fake` or the LLM fails: the skill tagger, template Future Self answers, the Kahani question bank, a rule-based lesson split with cloze quizzes. Never add an LLM-only path.
- **External services only through `app/providers.py`.** Each has a dev/mock implementation, so the server runs with an empty `.env`.
- **Same logic for REST and sync:** an endpoint and its outbox event call the same service function (for example `missions.create_attempt`).

## AI and voice (see `docs/ai_voice_plan.md`)

- **Demo languages:** Hindi and English only.
- **The phone sends audio, the server sends text back.** The server does speech-to-text with faster-whisper running inside it (`pip install -e "server[asr]"`). Pick the speech provider with `ASR_PROVIDER` (`local | groq | bhashini`, default `local`), plus `ASR_MODEL` and `ASR_DEVICE`. The other providers act as backups when they are configured.
- **The AI provider is swappable** with `LLM_PROVIDER` (`local | groq | fake`) and `LLM_BASE_URL` for a local Ollama or vLLM server (any OpenAI-compatible `/v1` endpoint). It always goes through `llm.py`. Tests use `fake`.
- **The phone speaks replies** with its own TTS (`flutter_tts`). Only the first Kahani welcome question is pre-recorded.
- **Kahani questions adapt to each student** through `POST /kahani/next`, which covers the topic checklist: interests, strengths, subjects, family_work, place, hopes.
  - It never asks about caste, religion or income; that belongs only in Haq, with consent.
  - The backup question bank lives in `server/app/prompts/kahani_questions.json` and ships to phones in the content pack. When offline, the app uses it, saves the audio to the outbox, and sends it on reconnect.

## Contracts and conventions

- `infra/openapi.yaml` and `infra/supabase/migrations/0001_init.sql` are **generated** from the code. Never edit them by hand: change the schemas or models, then run `export_openapi` / `gen_schema_sql`. `tests/test_health.py` fails if either is stale.
- The contract is frozen at noon on day 1. After that, schema changes go through workstream A (integration lead).
- Errors are always `{"error": {"code", "message"}}` (raise `AppError` and its helpers). An external service being down returns 503 `provider_unavailable`.
- Data CSVs: list columns (`skill_ids`, `career_ids`, `synonyms`) are `;`-separated. `data/common_careers.json` lists the career ids excluded from wildcards.
- The user always comes from the bearer token. Never take a `user=` query parameter for the caller's own data.
- Money is integer rupees. Wages are **monthly** rupees (`*_month_inr`).
- Every scheme row has `source_url` and `last_checked`, and every rule is checked against its official notice.
- Never commit secrets: `infra/.env`, keystores and `key.properties` are gitignored. Use test keys only.

## Privacy

- Voice consent is recorded on first launch in `consents`, with a guardian flag for users under 18.
- Strip PII before every LLM call, and log sensitive actions to `audit_log`.
- Phones are stored only as an HMAC hash (`users.phone_hash`) and a Fernet ciphertext (`users.phone_enc`). No response schema may expose either, and minors never see mentor numbers.
- Unknown age counts as a minor: mission pay becomes learning credits, never a payout.

## Workstreams (owners assigned on day 1)

| | Scope | Owner |
|---|---|---|
| A | Backend, platform, payments, Metabase, deploy, `demo_reset`, integration lead | TBD |
| B | Flutter app, `kaabil_core`, student screens, Drift + outbox | TBD |
| C | Voice (Vosk, BHASHINI, Whisper), hotspot hub, WhatsApp/SMS, teacher mode screens | TBD |
| D | LLM, profile, scoring, Future Self, VC, teacher modules, both rule evaluators | TBD |
| E | Data, partner portal, field test, pitch deck | TBD |

## Checklist upkeep

When an item in `docs/CHECKLIST.md` meets its definition of done (merged, CI green), tick it in the same commit. Partly finished items stay unticked with a *started:* note.

## Change log

- 2026-11-07: Merged the AI and voice plan into the server:
  - `LLM_PROVIDER=fake|local|groq` (one OpenAI-compatible client) and `ASR_PROVIDER=local|groq|bhashini` (local faster-whisper via `server[asr]`).
  - `POST /kahani/next` is implemented to the plan's contract, with the backup question bank in `server/app/prompts/kahani_questions.json`, which ships in content packs.
  - `openapi.yaml` regenerated (75 operations), 75 tests.
- 2026-11-07: Server built (design in `docs/server-design.md`):
  - 19 routers, 74 operations, 29 tables, 68 tests.
  - `openapi.yaml` and `0001_init.sql` are now generated.
  - Added architecture rules: deterministic AI fallbacks, providers-only external access, and shared REST/sync logic.
  - `rules/SPEC.md` now defines how `ask_fact` is chosen.
  - `.env.example` rewritten with dev defaults.
- 2026-11-07: Created. Two-file CLAUDE.md scheme, sync rule, SessionStart sync hook, CI `claude-md` check. Layout matches plan v2; Android and web platform folders generated.
- 2026-11-07: AI and voice plan (`docs/ai_voice_plan.md`). Added `POST /kahani/next` to `infra/openapi.yaml`, and `ASR_PROVIDER`/`ASR_MODEL`/`ASR_DEVICE`/`LLM_PROVIDER`/`LLM_BASE_URL` to `infra/.env.example`. Added the "AI and voice" section.
