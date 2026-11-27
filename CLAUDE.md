# Kaabil: team instructions for Claude Code

Shared project memory for **Team Cache Me**. It is committed, so every teammate's Claude starts from the same facts. Personal preferences go in `CLAUDE.local.md` (gitignored).

## Project context

The project itself (problem, solution, agents, guardrails, tech choices, team decisions, open questions) is in `docs/KAABIL.md`, loaded here:

@docs/KAABIL.md

Other docs:
- `docs/PROFILE_FLOW.md`: draft profile-building flow (screens, one turn end to end, LangGraph graph, saved state). Read it when working on the profile or the Guide.
- `docs/architecture.md`: system and agent diagrams from the Round 2 deck.
- `docs/demo_script.md`: the 5-step demo.
- `docs/ROADMAP.md`: what is built, the features and USPs still to build, in priority order.
- `docs/PLAN_NEXT.md`: proposed design for the next features (fill any form, local jobs on WhatsApp, map, mentors, push, parent WhatsApp, cost and payback, vector search), with decisions, architecture, build order and owners. Draft for the team to comment on.

## Repo layout

```
CLAUDE.md, CLAUDE.local.md.example, README.md, LICENSE (Apache 2.0)
docs/                          KAABIL.md (source of truth), PROFILE_FLOW.md, architecture.md, demo_script.md, ROADMAP.md, PLAN_NEXT.md, images/
server/                        backend (FastAPI + MongoDB), controller / service / repository; see server/README.md
  kaabil/controllers/          HTTP only; login/account, chat, profile, careers, money, teacher, missions and notifications work
  kaabil/services/             business logic (filled as each feature is built)
  kaabil/repositories/         MongoDB access, the only layer that touches the database
  kaabil/models/               17 application collections + indexes    kaabil/dto/   request/response bodies
  kaabil/shared/               types every layer uses (languages, rupees, facts, profile fields, Kaabil Card...)
  kaabil/worker.py             background job worker (second process); jobs in services/job_service.py
  kaabil/integrations/         openrouter.py + sarvam.py + fcm.py; running Guide/Profile/Career/Eligibility graph; Proof Checker (agents/proof.py); other contracts draft
  kaabil/core/                 settings, errors, login token, roles
  vector/                      Atlas Vector Search index definitions (careers, schemes, profiles), created at startup
  openapi.json                 GENERATED contract (scripts/export_openapi.py); never edit by hand
voice_models&profiler_agent/   Nikunj's standalone prototype: on-device speech benchmarks + a Profile Agent + a Career Agent (career/; see its README)
app/                           Flutter. lib/main_profile.dart + lib/profile/: the minimal profile app for the new backend
                               (login, Know me, profile, Kaabil Card, Village Missions, teacher view). lib/main.dart and the rest: OLD PoC app, kept
packages/kaabil_core/          Dart API client; src/profile.dart, src/village_missions.dart + the "new backend" section of api.dart are current
partner_web/                   OLD partner portal (earlier PoC); to be rebuilt
data/                          OLD starter data (earlier PoC); to be replaced
.github/                       CI (claude-md check, server lint/types/tests/contract, Dart/Flutter checks on the OLD apps)
.claude/hooks/                 SessionStart script: warns when CLAUDE.md on origin/main is newer
```

Anything marked OLD follows the earlier plan (SQL database, faster-whisper + BHASHINI, Hindi module names like Kahani / Haq / Career GPS, 3 + 2 careers). Don't build on it; `docs/KAABIL.md` wins.

## Commands (app)

Flutter 3.50 (`brew install --cask flutter`). From `app/`:

```bash
flutter pub get && flutter analyze && flutter test
flutter run -d chrome -t lib/main_profile.dart --dart-define=KAABIL_API=http://localhost:8000   # profile app
```

## Commands (server)

Run from `server/` with [uv](https://docs.astral.sh/uv/) (Python 3.12):

```bash
uv sync                                          # .venv with all packages
uv run ruff check . && uv run ruff format --check .
uv run mypy                                      # strict
docker compose up -d                             # local MongoDB with vector search (mongodb-atlas-local, ~1 GB), needed by the database tests
uv run --env-file .env uvicorn kaabil.main:app --reload   # run the API at http://localhost:8000/docs
uv run --env-file .env python -m kaabil.worker   # background jobs (second process; Ctrl+C stops it)
uv run pytest -q                                 # warnings are errors
uv run --env-file .env python -m scripts.seed_users scripts/seed_users.example.json   # give test phones their roles
uv run --env-file .env python -m scripts.seed_careers   # load the career catalogue before starting the API
uv run --env-file .env python -m scripts.seed_schemes   # load the scholarship catalogue before starting the API
uv run --env-file .env python -m scripts.seed_missions  # load the Village Missions catalogue
uv run python -m scripts.export_openapi          # regenerate openapi.json after any schema or endpoint change
uv run --env-file .env python -m scripts.try_voice --audio a.wav --lang hi   # try voice live (needs SARVAM_API_KEY)
uv run --env-file .env python -m scripts.try_profile   # Guide/Profile console (needs OPENROUTER_API_KEY)
uv run --env-file .env python -m scripts.show_traces   # recent LangSmith traces in the terminal (needs LANGSMITH_API_KEY)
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

- 2026-11-27: Notification service, background worker and push (Jagdeep Singh), phase 1 of `docs/PLAN_NEXT.md`. New collections `notifications` (unique `key`, so nothing is sent twice even after a restart; `text_key` + `values`, written per language later; status queued, sent, read, failed), `devices` (FCM token unique per device) and `jobs`. `services/notification_service.py`: `notify()` on `in_app` (stored), `push` (FCM to every device; an unregistered token is removed) or `whatsapp` (a `ChannelSender` the WhatsApp integration provides; until then it waits as queued); failed sends are recorded, not raised. `integrations/fcm.py`: FCM HTTP v1 through httpx with a service-account access token (RS256 JWT); settings `FCM_PROJECT_ID`, `FCM_SERVICE_ACCOUNT_FILE`, `FCM_TIMEOUT_S`; push is skipped when unset; key files go in the git-ignored `server/secrets/`. Worker `python -m kaabil.worker` (`services/job_service.py`, `repositories/job_repository.py`): claims due jobs under a lease, retries with backoff, repeats recurring jobs, stops cleanly on SIGINT/SIGTERM; only a `heartbeat` job for now. Endpoints `POST /devices`, `DELETE /devices/{token}`, `GET /notifications`, `POST /notifications/{id}/read` (student, teacher, mentor; own only). New server dependency: cryptography (RS256 signing for pyjwt).
- 2026-11-27: Shared pieces for the next features: files, embeddings, vector and geo indexes (Jagdeep Singh). Encrypted file storage: `services/file_service.py` (save, read, delete, `delete_owner` for "delete my data"; owner-only; size and type limits per kind, checked against the first bytes), AES-256-GCM with `FILE_ENCRYPTION_KEY` (required in prod), bytes in GridFS bucket `file_blobs` behind a `FileStore` protocol (`integrations/storage.py`), details in the new `files` collection; no endpoints yet. Embeddings: `integrations/embeddings.py`, BGE-M3 (1024) from an OpenAI-compatible API, OpenRouter `baai/bge-m3` by default with the OpenRouter key (`EMBEDDING_*` settings), `text_hash` so text is embedded again only when it changes, `FakeEmbedder` for tests; the profile stores `embedding_model` and `embedding_hash`. Vector indexes: JSON in `server/vector/`, created or updated at startup by `repositories/search_indexes.py`, skipped on plain `mongo:8`; `2dsphere` indexes declared like any other. Local and CI MongoDB are now `mongodb/mongodb-atlas-local:8.0.38` (new volume names; `docker compose up -d` downloads it once), and `MONGO_URL` defaults to `mongodb://localhost:27017/?directConnection=true`. Career ranking is unchanged (phase 2). New dependency: cryptography.
- 2026-11-25: Proof Checker reads metadata and looks for AI-made photos (manusingh 090). Before the photo record is stripped, `integrations/agents/proof.py` reads the camera make and model, the Software tag (editing apps such as Photoshop or Snapseed), C2PA Content Credentials, and any AI tool named in the JPEG APP segments, PNG text chunks or XMP: the IPTC `trainedAlgorithmicMedia` / `compositeSynthetic` labels, Midjourney, DALL-E, Stable Diffusion (also its saved prompt), ComfyUI, Firefly, FLUX and others; it also notes exact AI-generator sizes (1024x1024 and so on). The vision model now also answers `looks_ai_made` (yes, no, not sure) with `ai_clues`. `ProofCheck` gains `camera`, `software`, `edited_with`, `content_credentials`, `ai_tool`, `ai_size`, `looks_ai_made`, `ai_clues` and a computed `ai_generated` (likely only when the file names an AI tool; possible on AI signs or an AI size without camera details; otherwise no_signs). New teacher flags, most serious first. The teacher's sign screen shows a "Made by AI?" panel. All advice, never proof: metadata can be stripped and no detector is reliable. No new dependencies.
- 2026-11-25: Village Missions with the Proof Checker (manusingh 090). Catalogue `scripts/data/missions.json` (8 real village tasks in English, Hindi and Marathi; each CSR-funded at ₹100: ₹70 student, ₹10 teacher, ₹20 Kaabil), types in `shared/missions.py`, seeded by `scripts/seed_missions.py`. New collections `missions`, `mission_tasks` (photo stored resized without its EXIF record) and `ledger` (one entry per share, written once). Student: `GET /missions`, `POST /missions/{id}/accept` (needs a class), `POST /missions/{id}/proof` (photo; the same photo again is a safe retry). Proof Checker `integrations/agents/proof.py`: code reads GPS and time from EXIF and flags a reused photo by perceptual hash (dHash); a vision model (new `OPENROUTER_VISION_MODEL`, default Qwen2.5-VL, falling back to the profile model) says whether the photo shows the task and whether faces are visible. It only advises. Teacher: `GET /teacher/missions` with flags, `POST /teacher/missions/{task_id}/decide` (approve, or redo with a note); new alert kind `mission_to_sign`. Approval writes the ledger (a student not known to be 18+ has their share `held_for_guardian`) and a Proof of Skill shown on the profile and the public card (`proofs`, never the photo). Photos: `GET /missions/tasks/{id}/photo` only for the student and their teacher; never in traces (data URLs are reduced to their size); removed with the profile. App: Village Missions tile, `mission_screens.dart` (list with earnings, mission with steps and money split, photo upload; teacher sign screen with photo and checks), Proofs of Skill on the Kaabil Card; `kaabil_core` `src/village_missions.dart`. New server dependency: pillow. Face blurring is not done yet (photos are kept private instead).
- 2026-11-25: Ready for the industry-expert review (manusingh 090): README rewritten (problem, what works, how it works, run it, repo map with old folders marked), new `docs/ROADMAP.md` (built vs planned, USPs, P0 to P2 plan with Village Missions first), app screenshots in `docs/images/app_screens.png`, demo script brought up to date, stale "501" and collection counts fixed in `server/README.md` and `LANGGRAPH.md`, status notes on `partner_web/`, `data/` and the voice prototype. Docs only; no code or dependency change.
- 2026-11-22: LangSmith traces in the terminal (Jagdeep Singh): `scripts/show_traces.py` prints recent chat turns as a tree of steps with time, tokens, cost and errors, read with the LangSmith key (`--limit`, `--thread`, `--errors`, `--details`), so the site is not needed. Read only. Uses the newer `runs.query` API. No new dependencies.
- 2026-11-22: LangSmith tracing: direct `langsmith>=0.15,<1` dependency; `integrations/tracing.py`
  groups graph and provider spans by conversation and redacts trace copies. Chat turn roots include
  replay/stage metadata; OpenRouter traces each attempt and validation, preserving token usage and
  provider cost; Sarvam voice calls are custom spans with audio sizes. Defaults in `.env.example`:
  US endpoint, agent `kabbil`, environment `local`. Shutdown flushes traces. `server/LANGSMITH.md`
  documents setup; `uv run --env-file .env python -m scripts.try_tracing` runs synthetic provider
  checks with temporary checkpoints. No API contract change.

- 2026-11-21: Know me asks name and age first (Jagdeep Singh), outside the five questions and skipped when known, with ideas from Nikunj's prototype (`voice_models&profiler_agent/proto/agent.py`): an age that does not fit the class or course is asked again, a later answer contradicting age, class or place is asked about ("which is right?"), and an off-topic question gets one short answer before the question again. The name goes on the account (card first name), age becomes a confirmed `age` fact, so Plan my path no longer asks it. The name stays out of the interview model's input. Test marker `intro`.
- 2026-11-21: Teacher sees their students (Jagdeep Singh): `GET /teacher/students` (optional `class_id`) lists everyone in the teacher's classes with Know me status, class or course and place, path count, scholarship counts and open alerts; `GET /teacher/students/{student_id}` adds the five Know me fields, card, path titles, scholarship names with status (no reasons, which can reveal income) and open alerts. Never private answers. In the app the teacher view has a dark header and a bottom bar (Home, Students, Class); a student page opens from the Students tab. Fixed: an interest already listed as a skill is dropped (profile fields and the card, also for saved profiles), so the card no longer shows the same words twice.
- 2026-11-21: Teacher view in the app (Jagdeep Singh): a teacher phone logs in to a Teacher home (`app/lib/profile/screens/teacher_screens.dart`): make a class and show its join code, "Profiles to check" (Verify or Ask for changes with a note), "Alerts" (Done). Students get a "Join your class" box on Home and see the teacher's note on Home and My profile. `kaabil_core`: `src/teacher.dart`, `joinClass`, `Me.className`. No new dependencies.
- 2026-11-21: Teacher view on the server (Jagdeep Singh): a teacher (role from `seed_users`) makes a class with `POST /teacher/classes` and gets a 6-character join code (`GET /teacher/classes` lists them; join codes are unique); a student joins with `POST /me/class`, and `UserOut` now has `school_class`. `GET /teacher/profiles` and `POST /teacher/profiles/{student_id}/verify` (verify marks the profile and Kaabil Card verified; request_changes needs a note the student sees). `GET /teacher/alerts` and `POST /teacher/alerts/{id}/close`. A teacher sees only students in their own classes. Joining with a profile already waiting raises a "profile to verify" alert for the new teacher. New `repositories/class_repository.py`, `alert_repository.py`, `services/teacher_service.py`. No new dependencies.
- 2026-11-21: Find money asks one short question per turn (Jagdeep Singh), only for facts that can still change a result, with tap answers: replies carry `choices` (`[{id, label}]`, labels in the student's language, always a `skip`) and the app sends the tapped `id` as the new `choice` form field of `POST /chat/turn`. Taps and typed plain numbers are read by code, with no model call; "Change" at the read-back starts the questions again. Fixed: the app replayed Kaabil's last reply when the student tapped Accept or Send. The results message is now short (what looks open, how many need checking or are not open); the reasons are on the screen.
- 2026-11-21: Find money and Plan my path results follow the team's "Kaabil UI Concepts" Haq and CareerGPS boards (Jagdeep Singh), with less text at first and the rest on a tap: scholarship counts, short scheme cards with "Why?" opening the rule checklist and schemes not open folded into one row; a row of path cards to pick from, three numbers, a first-steps timeline, "Why it fits you" and "Watch out" folded. Apply shows the official link to copy (no new dependency). Names stay as in `docs/KAABIL.md`.
- 2026-11-20: Find money in the app (Jagdeep Singh): the Find money tile opens the chat in `workflow: 'eligibility'` (consent Yes / No, question, read-back, "See my scholarships") or the saved check; new `app/lib/profile/screens/money_screens.dart` (My scholarships, Scheme details with each rule's verdict and official clause, documents, apply link). `kaabil_core`: `src/money.dart`, scheme cards in chat replies, `getEligibility`. Catalogue text (criteria, benefit) is English for now; scheme names are never translated.
- 2026-11-20: Find money, part 2 (Jagdeep Singh): the Eligibility Agent in the graph (`integrations/agents/eligibility_runtime.py`, contracts in `eligibility.py`): consent for income and gender (saved as `sensitive_consent_at`), one question for only the facts that can still change a result, read-back (₹3,00,000) and confirmed facts, then one AI call per open scheme in parallel with clause-quote checks, combined with the rules engine; code-written summary, scheme names locked in translation, `eligibility_check` teacher alert on a disagreement. New stages `eligibility_consent`, `eligibility_questions`, `eligibility_readback`; chat cards `kind=scheme`; endpoints `GET /eligibility/me`, `GET /schemes`, `GET /schemes/{scheme_id}`. The old "being built" placeholder is gone.
- 2026-11-20: Find money, part 1 (Jagdeep Singh): scheme catalogue `scripts/data/schemes.json` (types in `shared/schemes.py`, seeded by `scripts/seed_schemes.py` into the new `schemes` collection) with 4 schemes whose clauses are copied word for word from official text: PM-USP Central Sector Scholarship, Maharashtra Rajarshi Shahu Maharaj fee scheme, AICTE Pragati (degree, diploma). Each criterion cites a clause; hard limits are rules. Rules engine `integrations/agents/eligibility_rules.py` (no LLM): a rule's not-met vetoes the AI, a missing fact is never a no, a disagreement goes to a teacher. New `eligibility_checks` collection for each student's latest results. NMMSS and SC Post-Matric are left out until their official text is read.
- 2026-11-20: 25 graduate career paths (Jagdeep Singh), catalogue version 2 (59 paths): UPSC, MPSC Rajyaseva, SSC CGL, bank PO, Talathi, PSI, Army / Air Force officer (CDS, AFCAT), RRB NTPC, B.Ed teacher, assistant professor, MBA, CS, CMA, NATS graduate apprentice, rural development, digital marketing, customer support, field sales, HR, own tuition class, librarian, FPO manager, microfinance officer, translator / content writer, tax and GST consultant. Ages and eligibility confirmed from public pages where possible; pay is `official` only for central pay-matrix levels, otherwise `estimate`; each path's `sources` says what still needs a person to confirm. For degree students the shortlist now ranks routes that need a degree higher (+2) and Class 10 entry routes lower (-1). Re-seed: `python -m scripts.seed_careers`.
- 2026-11-19: Faster Plan my path (Jagdeep Singh): the plan is made in two steps, one short call choosing the paths (`CareerChooseOut`), then one call per card writing why, watch-out, steps and headline (`CareerExplainOut`), up to 8 at the same time; cards added by code (named goal, non-STEM) are explained too, and a failed card call keeps the card without the why. Measured live: the plan step went from about 46 s to 21 s. `OPENROUTER_CAREER_MAX_TOKENS` now caps each call. The app says what is happening and that it takes about 20 seconds.
- 2026-11-19: Plan my path in the app (Jagdeep Singh): the Home tile opens the Know me chat in `workflow: 'career'` (questions, read-back, "See my paths"), or the saved plan; new `app/lib/profile/screens/career_screens.dart` (My paths with Interested / Not for me and ruled-out paths; Path details with every route's status, study, ladder, pay, links and sources). `kaabil_core`: `src/career.dart`, career cards in chat replies, `getCareerPlan`, `getCareerPath`, `careerFeedback`. Card text written by the Career Agent is English for now; titles come translated from the catalogue.
- 2026-11-19: Saved facts that change class or course or place (Plan my path when Know me had none, or `POST /profile/me/facts`) now rebuild the Kaabil Card, which then waits for the teacher again; other facts leave the card and the check alone (Jagdeep Singh).
- 2026-11-19: Plan my path / Career Agent (Nikunj): a Career node in the LangGraph graph (`integrations/agents/career_runtime.py`, `career_rules.py`, `career.py`), ported from the prototype: rules decide which routes a student can take, the LLM explains with the student's words, and code strips money and keeps rule-approved routes, a named goal and 2+ non-STEM paths. It asks only missing facts (class or course if unknown, Class 11-12 `school_stream`, `age`, `can_relocate`; new FactKeys), reads them back and saves them as confirmed facts. New collections `careers` (34 paths seeded by `scripts/seed_careers.py` from `scripts/data/careers.json`), `career_plans`, `career_feedback`; endpoints `GET /careers/me`, `GET /careers/{career_id}`, `POST /careers/me/feedback`, and `POST /profile/me/facts` (was 501). Chat cards can be `kind=career`; new stages `career_questions` and `career_readback`. `AgentApi.structured` takes `role` and `max_tokens`; settings `OPENROUTER_CAREER_MODEL` and `OPENROUTER_CAREER_MAX_TOKENS`. No new dependencies. See `server/LANGGRAPH.md`.
- 2026-11-19: Kaabil Card in the reader's language (Jagdeep Singh): the card stays saved in English; `GET /profile/me`, `PATCH /profile/me`, `PUT /profile/me/studies` and `GET /cards/{code}` take `?lang=` and return the card translated with Sarvam (`card.lang`), saved per language in `profiles.card_text` and redone only when the card changes; English if Sarvam fails. Chat replies show the saved card in the chat language. The Profile Agent now writes daily life and proud moment as phrases without I/my, so Hindi and Marathi need no gender.
- 2026-11-19: Know me asks for class or course and place first (Jagdeep Singh), outside the five questions: a small checked model call (exact quote, allowed values, no guesses), part of the read-back, saved as confirmed facts (`course_level`, `class_level`, `course_name`, `year_of_study`, `district`, `state`) and shown on the Kaabil Card (`studies`, `place`). `GET /profile/me` returns `studies`; new `PUT /profile/me/studies` edits them. Tests about the five questions turn the studies question off; tests marked `studies` cover it.
- 2026-11-19: Profile app restyled to the team's "Kaabil UI Concepts" design (Jagdeep Singh): Home with a main-action card and tiles (Plan my path and Find money marked "Soon"), Know me as a chat with the answer shown while Kaabil thinks, the blue Kaabil Card with QR and Kaabil ID, a new login screen. Names stay as in `docs/KAABIL.md`. Shared widgets in `app/lib/profile/ui.dart`; no new dependencies.
- 2026-11-19: Kaabil's replies into Hindi and Marathi use Sarvam `mayura:v1` (Hindi formal, Marathi classic-colloquial) for a respectful, gender-neutral "you"; the student's words still go to English with `sarvam-translate:v1`, which had chosen a gender ("करती हैं") and mixed in "तुम" / "तू". Setting `SARVAM_REPLY_TRANSLATE_MODEL` (empty turns it off). Re-ask fix and Flutter CI fix merged (PRs #14, #15).
- 2026-11-19: Minimal profile app (Jagdeep Singh): `app/lib/main_profile.dart` and `app/lib/profile/` (login, Know me with voice and spoken replies, profile edit/delete, Kaabil Card with QR); new profile API in `kaabil_core` (`src/profile.dart`); the earlier app is untouched. Server allows browser calls from any localhost port outside prod (`CORS_ORIGINS` for others). New app dependency: just_audio. Flutter 3.50 marks `package:flutter/material.dart` deprecated (wants `material_ui`); new files mark that import as accepted.
- 2026-11-19: Student profile after the interview (Jagdeep Singh): the Kaabil Card gets its share code when the profile is first saved and is public at `GET /cards/{share_code}` with `verified` false until a teacher checks it; `PATCH /profile/me` edits the five fields (card rebuilt, back to waiting for the teacher); `DELETE /profile/me` removes the profile, card, threads, messages and saved graph state. `LANGGRAPH.md` commands now work on macOS/Linux and use the shared `docker compose up -d`.
- 2026-11-19: Live OpenRouter calls verified Guide routing, Profile extraction, corrections, typed confirmation, duplicate replay and MongoDB profile/checkpoint recovery after restart. Nemotron structured calls disable optional reasoning to leave room for JSON within the response budget; Qwen retains its supported request parameters. Keys stay in the ignored server/.env.
- 2026-11-18: Implemented Guide + Profile with OpenRouter: Perplexity Decider Flash uses `/api/alpha/decisions`; a configurable open LLM returns validated profile JSON, with a configurable fallback. LangGraph state uses a restricted turn-input schema; code handles five questions, one re-ask, quoted extraction evidence, read-back and corrections. Wired `POST /chat/turn`, `GET /profile/me` and signed five-minute audio playback. MongoDB checkpoints, ownership checks, cross-worker leases, cached replies, retry-safe confirmation and class teacher alerts. Typed Hindi/Marathi use OpenRouter translation when Sarvam is absent; existing Sarvam voice is wired in when configured. Small deterministic PII redactions; general Presidio/Granite remain planned. Setup: `server/LANGGRAPH.md`. Dependencies: langchain-core, langgraph, langgraph-checkpoint-mongodb; locked with uv. Tests mock all model calls and exercise MongoDB persistence/restarts. Career/Eligibility remain honest unavailable routes and their output contracts are retained.
- 2026-11-18: MongoDB and prototype login (Jagdeep Singh): `server/docker-compose.yml` (mongo:8), `repositories/mongo.py` and `user_repository.py`, indexes created at startup. Login is a phone plus the fixed code `1234` (`DEV_OTP`); a known phone keeps its role, a new phone is a student; roles set with `scripts/seed_users.py`. JWT tokens; `/auth/otp`, `/auth/verify`, `GET/PATCH /me`, `/me/consent` work. Users store `phone_hash` and `phone_last4`; `otp_codes` dropped. CI's server job runs a MongoDB service. New dependencies: pymongo, pyjwt, uvicorn (runs the API).
- 2026-11-18: Voice inside the server through Sarvam (Jagdeep Singh): `integrations/sarvam.py` (saaras:v4 speech to text, sarvam-translate:v1, bulbul:v3 text to speech), `services/voice_service.py` (hear, say), scheme-name lock and number words (from Nikunj's prototype), `scripts/try_voice.py`, `server/.env.example`. The draft separate voice-service contract (`integrations/voice.py`) is removed. New dependency: httpx.
- 2026-11-17: Server layered as controller / service / repository (Jagdeep Singh): `routes/` is now `controllers/`, `schemas/db` is `models/`, `schemas/api` is `dto/`, `schemas/common.py` and `domain.py` are in `shared/`, the agent and voice drafts are in `integrations/`, errors and roles in `core/http.py`. New empty `services/` and `repositories/`. A test enforces which layer may import which. API contract unchanged.
- 2026-11-17: New backend schemas (Jagdeep Singh) in `server/`: shared types, 26 MongoDB collections with indexes, draft LangGraph state and agent outputs, draft voice contract, API models and 55 endpoint signatures (501 until built), Atlas vector indexes, generated `server/openapi.json`. Python 3.12 via uv; packages fastapi, pydantic, python-multipart, and pytest, ruff, mypy for checks. CI `server` job is back (lint, types, tests, contract check).
- 2026-11-17: Removed the earlier PoC backend (`server/`, 19 routers on SQLAlchemy) and `infra/` (Supabase migrations, Metabase, old `openapi.yaml`, docker-compose). Dropped the server CI job until the new backend has tests; the `claude-md` check now watches `server/openapi.yaml`, `server/pyproject.toml` and `server/.env.example`.
- 2026-11-17: Docs reset to the new approach (Jagdeep Singh). Removed the earlier PoC docs (checklist, server design, AI and voice plan, AI setup, API notes, field test, rules spec). Added `docs/KAABIL.md` as the source of truth, `docs/PROFILE_FLOW.md`, the deck's diagrams, a new demo script and README. Rewrote this file; old code is marked OLD.
