# Kaabil: team instructions for Claude Code

This is the shared project memory for all 5 members of **Team Cache Me** (Army Institute of Technology, Pune). It is committed to the repo, so every teammate's Claude starts from the same facts and rules. Personal preferences go in `CLAUDE.local.md` instead (see "Two CLAUDE.md files").

**Read the section you need, not the whole file.** Sections run from orientation (what and why), to working rules (how), to reference (endpoint map, data model, recipes), to the change log at the end.

---

## 1. Project at a glance

**Kaabil** is a voice-first career, scholarship and earning companion for rural students in India. It was built for the **Citi India Hackathon** problem "Reimagining Education & Economic Empowerment for Rural India" as a **5-day proof of concept**.

Six modules (the plan builds all of them in code):

| Module | What it does | Main endpoints |
|---|---|---|
| **Discover: Kahani + Kaabil Card** | The student tells their story by voice. Adaptive questions lead to a skill profile with the student's own quotes. | `/kahani/next`, `/profile/extract` |
| **Discover: Future Self** | The student asks a voice question about a career and gets an answer grounded in our data. | `/future-self/ask` |
| **Learn: Career GPS** | 3 best-fit careers plus 2 "wildcards", compared on time, cost, income and odds, then a weekly plan. | `/careers/recommend`, `/plan` |
| **Opportunity: Haq engine** | Scholarship and scheme eligibility from rules (eligible / maybe / no), with documents and deadlines. | `/eligibility/check` |
| **Prove: Gaon Missions** | Paid local tasks, captured offline. The teacher approves, and the student gets a signed credential plus pay or credits. | `/missions`, `/attempts/{id}/approve` |
| **Connect: Door Openers, listings** | Verified mentors (WhatsApp bridge), apprenticeships and internships from partners. | `/mentors/*`, `/threads/*`, `/listings` |
| **Facilitator + teacher modules** | Teacher roster, flags and nominations. Teachers record lessons that the AI turns into micro lessons and a quiz, sold for a small price. | `/teacher/*`, `/modules/*` |

Supporting platform pieces: offline outbox sync, a teacher-phone hotspot hub, content packs, a partner portal, a district dashboard (Metabase), and an admin review queue.

**Demo story (8 minutes):** Phone A is the student Pooja (Class 10, Hindi), Phone B is her teacher, and a laptop runs the partner portal and dashboard. The 10 beats are in `docs/demo_script.md`.

**Sources of truth, in priority order:**
1. `Kaabil_PoC_Plan_v2.pdf` (outside the repo, in the team folder): the overall plan, scope tiers, schedule and workstreams.
2. This file: the current agreed rules and facts.
3. `docs/server-design.md`: server architecture and every deviation from the plan.
4. `docs/ai_voice_plan.md`: AI and voice decisions (speech-to-text, swappable AI, adaptive Kahani).
5. `rules/SPEC.md`: exact eligibility rule semantics, which Python and Dart must both follow.
6. `docs/CHECKLIST.md`: what is done and what is left (ticked items only).

---

## 2. Current status (update when it changes)

**Built and tested:**
- **Server (`server/`):**
  - 19 routers, **78 operations**, 29 tables, **81 tests** passing.
  - Runs with **no keys**: SQLite, dev OTP `123456`, fake AI using the deterministic fallbacks, local file storage, mock payments, console SMS.
  - `demo_reset` replays every demo beat on a synthetic district.
- **Partner portal (`partner_web/`), a Flutter web app:**
  - Sign in by OTP (login only, so it never creates accounts) for **partners and admins**. Students and teachers are refused.
  - **Each organisation type gets its own portal** (menu, wording, accent colour, dashboard), built from the server's capabilities:
    - **Gram Panchayat:** Village tasks with templates, Scheme help for families, and gram sabha deadline reminders.
    - **NGO:** Outreach camp (screen students in a row with a running tally), community missions, internships.
    - **Employer:** Openings, Talent pool (privacy-safe counts), Verify candidate.
    - **District admin:** everything, plus the review queue and admin tools.
  - Dashboard: partner totals, plus district stats and pending reviews for admins.
  - Gaon Missions: list, post with a live student preview, and a detail page with privacy-safe attempts.
  - Openings: list, post with a plain-language **rule builder**, and a detail page with applications.
  - Scheme checker (Haq), credential verification (also public at `#/check`, no sign-in), and a catalog (careers, schemes, modules).
  - "Suggest a fix" for data change requests, an admin review queue, and admin tools (accounts, schools, SMS deadline reminders), plus settings.
  - Responsive: navigation rail on wide screens, drawer on narrow ones. Light and dark themes.
  - Checked live against the demo server (login and dashboard in the browser, every portal API call with curl).
- **Student and teacher app (`app/`), Flutter for Android and web,** built from the "Kaabil UI Concepts" design (8 screens):
  - Login by OTP (a new phone makes a student, or a teacher with the switch on; partners are refused), then first-run setup: name, class, date of birth, district, consent (guardian for under-18s).
  - Home with "ask by speaking": speech to text, then a keyword intent opens the right screen.
  - Kahani (spoken story, server-chosen questions, spoken by the phone, then `/profile/extract`) and the Kaabil Card (strengths with the student's own quotes, top fits, QR for a verified skill, WhatsApp share).
  - Career GPS (fits and wildcards, real numbers with a source link, week-by-week plan with ticks, ask your future self).
  - Haq (eligible / maybe / not now; a maybe asks the single `ask_fact` question by tap, typing or voice, then re-runs the rules), Gaon Missions with photo and voice proof, Wallet with credentials and QR.
  - Teacher mode: approve or send back with a 5-second undo, evidence photos, class list.
  - Offline: every GET is cached on the phone (`OfflineClient`), and every write goes through a persistent outbox with client UUIDs. Offline / back-online banners, and a demo switch that turns the network off.
  - Bilingual everywhere (Hindi first, English second, toggle on Home), and a Listen button on every screen.
  - 9 widget and unit tests. Checked live in the browser against the demo server (login, Home, Kahani to Kaabil Card, Haq, Missions, Career GPS, Wallet).
- **`packages/kaabil_core`:**
  - A typed API client (`KaabilApi`, covering every endpoint the portal and the app use, including multipart Kahani and speech, signed uploads and sync), models (`models.dart` for the portal, `student.dart` for the app), and helpers for rupees (Indian grouping) and dates. It has unit tests.
  - `rules.dart` is the interface only; the evaluator isn't written yet.
- **Repo tooling:** CI (server tests, Dart/Flutter analyze and tests, the `claude-md` check), the two-file CLAUDE.md scheme, and a checklist with a progress table.

**Written but never run against the live service** (each is a *started* item in the checklist):
- Setup for a real AI machine is in `docs/ai_setup.md` (Ollama + faster-whisper + bge-m3). `python -m scripts.ai_smoke_test` checks the whole AI chain against a running server and reports whether the real AI or a fallback answered. It passes in fake mode.
- faster-whisper on real audio, a real local LLM (Ollama or vLLM), and Groq (LLM and Whisper).
- BHASHINI ASR, TTS and translation. This is the riskiest, because it was written from the public ULCA API description.
- Supabase OTP and Storage, and Razorpay orders.
- WhatsApp Cloud API sending and media download, and Twilio or Exotel SMS.

**Not built yet:**
- In the app: Drift/SQLCipher (the cache and outbox use `shared_preferences` today), the hotspot hub, Vosk on the phone, the offline Kahani content pack, and the Openings, teacher modules and mentor screens.
- The Dart rules evaluator.
- The Metabase dashboards. In the portal, partner photo viewing and closing missions have no endpoint yet.
- Full real data in `data/`. Starter data exists (41 skills, 16 careers, 10 ITI courses, 1 exam), so Career GPS and the Kaabil Card work. **The wages, costs and demand levels in `careers.csv` are rough estimates** that workstream E must check against official sources. Schemes (only NMMSS) and the gold test profiles are still missing.
- Splitting audio into 30-second chunks, and the image-based mission photo check (a rule-based check stands in for now).
- The SessionStart hook registration (`.claude/settings.json` does not exist yet; see section 4).

---

## 3. Two CLAUDE.md files

| File | Committed? | Who edits | What goes in it |
|---|---|---|---|
| `CLAUDE.md` (this file) | Yes | Anyone, through a commit everyone can see | Facts and rules every member's Claude must share: layout, commands, contracts, conventions, status |
| `CLAUDE.local.md` | No (gitignored) | Each member, for themselves | Your name and git author, your workstream, local paths (Flutter SDK, phones), personal preferences |

- **Set up yours once:** `cp CLAUDE.local.md.example CLAUDE.local.md`, then fill it in.
- If the two files conflict on a project fact, **this file wins**. `CLAUDE.local.md` only adds personal preferences.
- **Git identity is personal.** Set `git config user.name` in your own clone to your own name, and record it in your `CLAUDE.local.md`. Never commit under another member's name.

---

## 4. Keeping this file in sync (mandatory)

**Any major or structural change updates this file in the same commit.** That includes:
- A top-level folder, package or app is added, removed or renamed.
- The API contract changes (`infra/openapi.yaml`), or the contract freeze is lifted.
- The data model changes (`infra/supabase/migrations/`) in a way other workstreams depend on.
- A rule evaluator semantic changes (`rules/SPEC.md`).
- A new external service, setting or key, or a dependency with architectural weight (`pubspec.yaml`, `pyproject.toml`, `docker-compose.yml`, `.env.example`).
- A build, test or run command changes, or a CI job is added or changed.
- A workstream owner, the project status (section 2) or a team rule changes.

**How:**
1. Edit the affected section and add a line to "Change log" at the bottom.
2. Commit it together with the change.
3. CI enforces this. `.github/scripts/check-claude-md.sh` fails the `claude-md` job when a push or PR touches structural paths without touching `CLAUDE.md`. If the change truly needs no update, put `[skip claude-md]` in a commit message.

**Every member syncs:**
- Run `git pull` before starting a Claude session.
- Restart Claude after a pull that changed `CLAUDE.md`, because Claude reads it only at session start.
- **The automatic warning is pending.** `.claude/hooks/claude-md-sync-check.sh` is written and tested. It warns when `origin/main` has a newer `CLAUDE.md`, or when you have no `CLAUDE.local.md`. It is **not registered yet**, because `.claude/settings.json` (which changes Claude Code's own config, so a human adds it) has not been committed. Until it is, pull manually. The JSON to add:

```json
{"hooks": {"SessionStart": [{"matcher": "startup|resume", "hooks": [{"type": "command",
  "command": "bash \"$CLAUDE_PROJECT_DIR/.claude/hooks/claude-md-sync-check.sh\"", "timeout": 15}]}]}}
```

---

## 5. Git and collaboration workflow

- **`main` must always be green.** Merge only when CI passes (server tests, kaabil_core analyze/test, app and partner_web analyze/test, `claude-md`).
- **Bigger or shared changes go through a PR** (branch, then PR, then merge), as PR #1 (`docs/ai-voice-plan`) did. Small, isolated fixes may go straight to `main` if CI stays green.
- **Before pushing, fetch.** If `main` moved, merge `origin/main` into your work, resolve conflicts, rerun the tests, then push.
  - Never force-push `main` unless the whole team agrees.
- **Conflicts in generated files** (`infra/openapi.yaml`, `infra/supabase/migrations/0001_init.sql`): don't hand-merge them.
  - Merge the *source* (schemas or models), then regenerate (section 7).
  - If someone hand-added an endpoint to `openapi.yaml`, implement it in the server so the generated file contains it. Otherwise regenerating silently deletes their contract. PR #1's `/kahani/next` was handled this way.
- **Commit messages:** an imperative subject under about 70 characters, then a body that says what changed and why. Commit under your own name. Personal rules about attribution trailers go in `CLAUDE.local.md`.
- **Never commit:**
  - `infra/.env`, keystores or `key.properties`.
  - `kaabil-dev.db`, `server/.storage/`, or Vosk and Whisper model files.
  - `CLAUDE.local.md` or `.claude/settings.local.json`.

---

## 6. Repo layout

```
CLAUDE.md, CLAUDE.local.md.example, README.md, LICENSE (Apache 2.0)
.github/workflows/ci.yml        CI jobs: claude-md, server, kaabil_core, flutter
.github/scripts/check-claude-md.sh
.claude/hooks/claude-md-sync-check.sh   SessionStart sync warning (registration pending, see section 4)

packages/kaabil_core/   pure Dart, shared by app + partner_web. NO Flutter or platform plugins: must compile for web
  lib/src/api.dart      KaabilApi: hand-written typed client (http), ApiException(status, code, message). Add a method
                        here for every endpoint a Dart client uses; replace with a generated client later (checklist B)
  lib/src/models.dart   typed models (fromJson / draft toJson) matching app/schemas field names
  lib/src/format.dart   formatInr (₹12,34,567), formatDate, daysUntil, humanize
  lib/rules.dart        three-valued evaluator (interface only so far)
app/                    Flutter app for students + teachers (Android and web), org in.kaabil. Dart SDK ^3.8. See app/README.md
  lib/main.dart         KaabilApp (MaterialApp.router) + the global NetworkBanner overlay
  lib/app/              state.dart (AppState: user, lang + t()/bi(), network, outbox, on-phone memory; AppScope,
                        context.app / context.api, AppStateRef mixin for dispose), router.dart (login -> welcome ->
                        student tabs / teacher mode), theme.dart (tokens in K, Baloo 2 + Noto Sans)
  lib/ui/widgets.dart   RoundButton, ListenButton, MicButton, Waveform, KCard, Pill, StatusTag, NetworkBanner,
                        SavedOnPhone, KBottomBar, Loader, EmptyState, BigButton, PhoneColumn
  lib/features/         auth (login, welcome, settings), discover (home, kahani, kaabil card, voice_intent),
                        future_self (career GPS, future self sheet), haq (screen + fact_questions), missions (list,
                        detail, status), wallet, teacher; learn, listings, mentors, modules are still empty
  lib/platform/         db/offline_client.dart (cached GETs), sync/outbox.dart (persistent jobs, client UUIDs),
                        voice/voice.dart (record + flutter_tts); hub is still empty
  android/, web/        generated by flutter create (manifest: INTERNET, RECORD_AUDIO, CAMERA, cleartext for dev)
partner_web/            Flutter web portal for panchayat / NGO / employer / admin. Depends ONLY on kaabil_core
                        (+ go_router, shared_preferences, url_launcher). Dart SDK ^3.8. Hash URLs (#/missions)
  lib/main.dart         PartnerPortal (MaterialApp.router), Session restored from browser storage
  lib/app/              session.dart (Session ChangeNotifier + SessionScope; context.session / context.api),
                        router.dart (go_router: auth redirect, admin-only /admin/*, public /login and /check), theme.dart
  lib/ui/               shell.dart (nav rail >=900px, drawer below), widgets.dart (PageBody, AsyncView, StatCard,
                        StatusChip, SectionCard, InfoBanner, ResponsiveGrid, EmptyState, ErrorPanel), rule_builder.dart
  lib/pages/            login, dashboard, missions_pages, listings_pages, eligibility, verify, catalog, data_change,
                        admin_pages (review queue + tools), settings

server/                 FastAPI backend. Design: docs/server-design.md
  app/main.py           create_app(settings): engine, sessionmaker, providers, CORS, error handlers, 19 routers, /health
  app/config.py         Settings (env vars + infra/.env); prod refuses dev secrets
  app/db.py             Base + make_engine (SQLite StaticPool for :memory:, FK pragma; Postgres pool_pre_ping)
  app/providers.py      builds every external adapter from Settings -> app.state.providers
  app/core/             errors.py (AppError), security.py (JWT, phone hash, Fernet, HMAC), deps.py (DbDep, UserDep,
                        StudentDep/TeacherDep/PartnerDep/AdminDep, require_roles), roles.py (Role, is_minor)
  app/models/           users.py (schools, users, classes, enrolments, consents, mentors), catalog.py (skills, careers,
                        courses, exams, schemes), learning.py (profiles, plans), missions.py (missions, attempts,
                        credentials), connect.py (threads, messages, listings, applications, nominations),
                        commerce.py (modules, lessons, purchases, wallet_ledger), platform.py (events, audit_log,
                        llm_cache, change_requests)
  app/schemas/          core.py (auth, consent, uploads, speech, profile, careers, plan, eligibility, sync),
                        work.py (missions, credentials, mentors, listings, modules, wallet, teacher, partner, admin)
  app/routers/          19 thin routers (see section 9)
  app/services/         business logic (see "Service map" below)
  app/prompts/          profile.txt, future_self.txt, kahani_next.txt, lessons.txt, kahani_questions.json (all shipped
                        in content packs)
  scripts/              seed.py, demo_reset.py, export_openapi.py, gen_schema_sql.py, ai_smoke_test.py
  tests/                conftest.py (fixtures + synthetic catalog), test_rules, test_units, test_auth_profile,
                        test_missions_sync, test_connect_commerce, test_kahani, test_health

rules/SPEC.md           three-valued evaluator spec (+ test_vectors/)
data/                   schemes.json, careers.csv, courses.csv, exams.csv, listings_seed.csv, skills_dictionary.csv,
                        gold_profiles.json, maybe_cases.json, missions.json, common_careers.json
infra/                  openapi.yaml (GENERATED contract), supabase/migrations/0001_init.sql (GENERATED),
                        docker-compose.yml (api + metabase), .env.example, metabase/dashboards/
docs/                   CHECKLIST.md, server-design.md, ai_voice_plan.md, ai_setup.md, api.md, architecture.md, demo_script.md,
                        field_test_results.md
voice_models&profiler_agent/   standalone Python prototype + benchmarks (NikPihu), not wired into server/ or app/:
                        voice models (speech-to-text + text-to-speech) measured inside a 2 GB memory cap, and a
                        Profile Agent (LLM via OpenRouter) that fills the student profile by voice. See its README.md
                        and JUDGES_BRIEF.md. Model weights live outside the repo (setup_models.py downloads them)
```

**Service map (`server/app/services/`):**

| Kind | Files |
|---|---|
| Pure logic (no I/O, easiest to test) | `rules.py`, `scoring.py`, `grounding.py`, `pii.py`, `skill_tagger.py`, `vc.py` (signing) |
| Domain flows | `profiles.py`, `kahani.py`, `careers.py` (recommend + Future Self), `plans.py`, `eligibility.py`, `missions.py`, `wallet.py`, `door_openers.py`, `modules.py`, `sync.py`, `content_pack.py`, `facilitator.py`, `admin.py`, `beckn.py`, `catalog.py` (data loader), `users.py`, `classes.py` (teacher-student access), `audit.py` |
| External adapters (built in `providers.py`) | `llm.py`, `asr_local.py`, `asr_fallback.py`, `bhashini.py`, `speech.py` (ASR chain), `embeddings.py`, `storage.py`, `payments.py`, `messaging.py`, `otp.py` |

---

## 7. Commands

Versions: Flutter 3.47.x stable, Dart 3.13, Python 3.11. Run the server commands from `server/`.

```bash
pip install -e "server[dev]"                    # backend + pytest  (extras: [asr] faster-whisper, [ml] bge-m3)
cd server && pytest                             # 81 tests, in-memory SQLite, no keys
cd server && python -m scripts.seed --demo      # load data/ + synthetic demo district into the dev DB
cd server && uvicorn app.main:app --reload      # http://localhost:8000/docs
cd server && python -m scripts.demo_reset --beat N   # wipe + reseed + replay state up to demo beat N (1-10)
cd server && python -m scripts.export_openapi   # regenerate infra/openapi.yaml   (--check to verify)
cd server && python -m scripts.gen_schema_sql   # regenerate infra/supabase/migrations/0001_init.sql (--check)
cd packages/kaabil_core && dart pub get && dart analyze && dart test
cd app && flutter pub get && flutter analyze && flutter test
cd app && flutter run -d chrome --dart-define=KAABIL_API=http://localhost:8000   # student app (Pooja +919000000001, OTP 123456)
cd app && flutter run --dart-define=KAABIL_API=http://<pc-ip>:8000               # phone (emulator default: 10.0.2.2:8000)
cd partner_web && flutter pub get && flutter analyze && flutter test
cd partner_web && flutter run -d chrome --dart-define=KAABIL_API=http://localhost:8000   # portal (API address also editable on login)
cd partner_web && flutter build web --dart-define=KAABIL_API=https://<api-host>          # static site in build/web
docker compose -f infra/docker-compose.yml up --build    # api :8000, metabase :3000
npx @stoplight/prism-cli mock infra/openapi.yaml         # mock API for app work
```

**Android setup on a fresh machine:**
1. Install the Flutter SDK and put it on PATH.
2. In Android Studio, under SDK Tools, install **Android SDK Command-line Tools**.
3. Run `flutter doctor --android-licenses` and accept the licences.
4. Connect a phone with USB debugging on, or create an emulator.

---

## 8. Server architecture

**Layers:**
- **Routers** handle the request only: parse it, check the role, call one service function, `db.commit()`, and shape the response. Business logic never lives in a router.
- **Services** hold the logic. An HTTP endpoint and its offline-sync event call the **same** service function, for example `missions.create_attempt`.
- **Providers** wrap every external service. `build_providers(settings)` creates them once per app and stores them on `app.state.providers`. Tests swap any one (`app.state.providers.llm = StubLLM(...)`); never monkeypatch globals.
- **Sessions:** sync SQLAlchemy 2.0, one session per request (`get_db`). Background tasks and webhooks open their own session from `app.state.sessionmaker`.

**Auth:**
1. `POST /auth/otp` sends the code: Supabase in deploy, or fixed `DEV_OTP_CODE` (123456) in dev.
2. `POST /auth/verify` checks it, creates the user if new, and returns **our own JWT** (HS256, 72 h). Only students and teachers can sign themselves up.
3. Partner, teacher and admin accounts are created by an admin (`POST /admin/users`). Mentors are created by a teacher invite.
4. Every other call sends `Authorization: Bearer <token>`. The user always comes from the token.

**Roles:** `student`, `teacher`, `mentor`, `partner`, `admin`.

**Partner types and capabilities (`app/core/roles.py`).** A partner account has a `partner_type`: `panchayat`, `ngo` or `employer`. What any account may do is a set of **capabilities**, computed by `capabilities_for(role, partner_type)`:
- The server returns them in `UserOut.capabilities` and enforces them with `require_capability(Cap.X)`.
- The portal builds its menu and route guards from the same list.

| Account | Capabilities (plus `verify_credentials`, `catalog`, `suggest_fix` for every partner) |
|---|---|
| panchayat | `post_missions`, `mission_templates`, `scheme_checker` |
| ngo | `post_missions`, `mission_templates`, `post_listings`, `scheme_checker`, `outreach_camp` |
| employer | `post_listings`, `talent_pool` |
| partner with no type (legacy) | the union of panchayat and NGO, minus `outreach_camp` |
| admin | all, including `district_stats`, `review_changes`, `admin_tools` |
| teacher | `post_missions`, `mission_templates`, `scheme_checker`, `suggest_fix`, `verify_credentials`, `catalog` |

To give a type a new power, add the capability in `roles.py`, guard the endpoint with `require_capability`, then add the menu item in `partner_web/lib/ui/shell.dart` (`navFor`, `routeCapabilities`).
- "Teacher of a student" means the teacher teaches a class the student is enrolled in (`services/classes.py: can_act_for_student`). Admins pass every such check.

**Errors:** every error is `{"error": {"code": "...", "message": "..."}}`, raised as `AppError` or a helper (`not_found`, `forbidden`, `bad_request`, `conflict`, `unavailable`).
- An external service being down returns 503 `provider_unavailable`.
- Request validation errors use FastAPI's 422 shape.

**Settings (`infra/.env`; every one has a working dev default):**

| Area | Settings | Values (default first) |
|---|---|---|
| Runtime | `ENV`, `PUBLIC_BASE_URL`, `DATABASE_URL`, `CORS_ORIGINS`, `AUTO_CREATE_TABLES` | `dev`/test/prod; SQLite file by default; `postgresql+psycopg://...` for Supabase |
| Secrets (required in prod) | `JWT_SECRET`, `PHONE_HASH_SALT`, `FIELD_ENCRYPTION_KEY` (Fernet), `VC_SIGNING_KEY_B64` (32-byte Ed25519 seed), `WHATSAPP_APP_SECRET` (if WhatsApp is on) | Generators are in `.env.example` |
| Auth | `AUTH_PROVIDER`, `DEV_OTP_CODE`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` | `dev` / supabase |
| Speech-to-text | `ASR_PROVIDER`, `ASR_MODEL`, `ASR_DEVICE`, `ASR_FALLBACK_MODEL`, `BHASHINI_USER_ID`, `BHASHINI_API_KEY` | `local` / groq / bhashini. The chosen one runs first; the rest are backups when configured |
| AI | `LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_MODEL`, `GROQ_API_KEY` | `fake` / local (Ollama or vLLM, OpenAI-compatible `/v1`) / groq |
| Embeddings | `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL` | `hash` (256-dim hashing) / bge-m3 (needs `[ml]`) |
| Storage | `STORAGE_PROVIDER`, `STORAGE_DIR`, `STORAGE_BUCKET` | `local` (signed PUT to `/uploads/local/...`) / supabase |
| Payments | `PAYMENT_PROVIDER`, `PAYOUT_PROVIDER`, `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | `mock` (instant capture) / razorpay; payouts `mock` / razorpayx (raises until configured) |
| Messaging | `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, `SMS_PROVIDER`, `SMS_ACCOUNT_SID`, `SMS_AUTH_TOKEN`, `SMS_FROM` | SMS `console` / exotel / twilio |
| Credentials, data | `VC_ISSUER`, `DATA_DIR` | `did:web:kaabil.example`, `data/` |

The server checks some combinations at startup: `LLM_PROVIDER=groq` needs a key and model, `local` needs a base URL and model, and `ENV=prod` refuses the dev secrets.

---

## 9. Endpoint map (contract: `infra/openapi.yaml`, 78 operations)

| Router | Endpoints | Who may call |
|---|---|---|
| auth | `POST /auth/otp`, `POST /auth/verify` (`create:false` = log in only; an unknown phone returns 404 `no_account`), `GET/PATCH /auth/me` | otp and verify: public; me: any user |
| consent | `POST /consent`, `GET /consent`, `POST /consent/{id}/revoke` | any user (their own) |
| uploads | `POST /uploads/sign`, `GET /uploads/object?key=` | sign: any user. object: the owner, the owner's teacher, an admin, or a participant in a thread holding that audio |
| speech | `POST /speech/asr?lang=` (multipart file), `POST /speech/tts` | any user |
| profile | `POST /kahani/next` (multipart), `POST /profile/extract`, `GET/PUT /profile/me` | student |
| careers | `GET /careers/recommend`, `GET /careers`, `GET /careers/{id}`, `GET /skills`, `POST /future-self/ask` | recommend: student; others: any user |
| plan | `POST /plan`, `GET /plan/me` | student |
| eligibility | `POST /eligibility/check`, `GET /schemes` | any user. Students' stored profile facts are merged under the request facts; a check never writes facts |
| sync | `GET /content-pack?since=` (zip), `POST /sync/events` | any user. A teacher may relay events for their own students (`user_id` on the event) |
| missions | `GET/POST /missions`, `GET /missions/templates` (ready-made tasks from `data/missions.json`), `GET /missions/{id}`, `POST/GET /missions/{id}/attempts`, `GET /me/attempts`, `GET /attempts/pending`, `POST /attempts/{id}/approve` | post a mission: capability `post_missions`; templates: `mission_templates`. Attempt: student. List attempts: the poster, teachers (own students), admin. Pending and approve: the student's teacher, or admin |
| credentials | `POST /credentials/issue`, `GET /credentials/issuer`, `GET /credentials/verify/{id}`, `POST /credentials/verify`, `GET /me/credentials` | issue: the student's teacher or admin; issuer and verify: **public** |
| mentors | `POST /mentors/invite`, `POST /mentors/verify`, `GET /threads`, `GET/POST /threads/{id}/messages` | invite: the student's teacher; verify: public (OTP); threads: participants (student, mentor, teacher) or admin |
| listings | `GET/POST /listings`, `GET /listings/{id}`, `GET /listings/{id}/applications`, `POST /applications`, `GET /me/applications` | post: partner or admin. Applications for a listing: the listing's owner or admin. Apply: student. Students' list includes eligibility and `ask_fact` |
| modules | `GET/POST /modules`, `GET /modules/{id}`, `POST /modules/{id}/process` (202, background), `POST /modules/{id}/publish`, `POST /modules/{id}/buy` | create, process, publish: the owning teacher or admin. Buy: any user. Lessons stay locked until bought (free modules are open) |
| wallet | `GET /wallet`, `POST /wallet/payout` | any user; payout is adults only |
| teacher | `GET /teacher/class`, `GET /teacher/flags`, `POST /teacher/classes`, `POST /teacher/classes/{id}/students`, `GET/POST /nominations` | teacher or admin (students may GET their own nominations) |
| partner | `GET /partner/missions`, `GET /partner/listings`, `GET /partner/talent-pool?district=` | missions and listings: partner (their own) or admin. Talent pool: `talent_pool` (employer, admin). It returns counts only, and any count under 3 is `null` |
| admin | `POST /admin/users` (`partner_type` required for partners), `POST /admin/schools`, `POST /admin/change-requests`, `GET /admin/review-queue`, `POST /admin/review/{id}`, `POST /admin/reminders/run`, `GET /admin/stats` | admin. Change requests: capability `suggest_fix` (partners, teachers) |
| beckn | `POST /beckn/search`, `POST /beckn/on_search` | public and unsigned (PoC) |
| meta | `GET /health` | public |

Some endpoints are left out of the contract on purpose:
- `PUT /uploads/local/{key}`: dev storage, reached through an HMAC-signed URL.
- `GET/POST /webhooks/whatsapp`: the GET is the verify handshake; the POST is checked with `X-Hub-Signature-256`.
- `POST /webhooks/razorpay`: checked with `X-Razorpay-Signature`.

---

## 10. Data model (29 tables; models in `server/app/models/`)

- **People:** `schools`, `users` (role, `partner_type` for partners, `phone_hash`, `phone_enc`, lang, dob, district, school_id, consent fields), `classes`, `enrolments`, `consents`, `mentors` (join_code, verified_at, `whatsapp_opt_in_at` = last inbound message).
- **Catalog** (from `data/`, carries `updated_at` for content-pack deltas):
  - `skills`
  - `careers` (wages in monthly rupees, `needs_migration`, `demand_tag`, `embedding` as a JSON list)
  - `courses`, `exams`
  - `schemes` (`rule` JSON Logic, `facts_needed`, documents, deadline, `source_url`, `last_checked`, `version`)
- **Learning:** `profiles` (facts, skills `[{skill_id, quote, confidence}]`, interests `{career_ids, text}`, constraints `{budget_inr, max_train_months, can_migrate, weekly_hours}`, embedding, source, version), `plans` (weeks JSON).
- **Missions:** `missions`, `mission_attempts` (photo_keys, audio_key, transcript, `ai_check`, `teacher_status`), `credentials` (`vc` JSON + Ed25519 signature).
- **Connect:** `threads` (student, mentor, teacher), `messages` (via `app`/`whatsapp`, unique `wa_message_id`), `listings` (optional `rule`), `applications` (unique per user + target), `nominations`.
- **Commerce:** `modules`, `lessons` (per language, quiz JSON), `purchases` (unique `order_id`), `wallet_ledger` (kind `credit` / `earning` / `payout`).
- **Platform:** `events` (client UUID primary key, status `applied` / `stored` / `rejected`), `audit_log`, `llm_cache` (sha256 key), `change_requests`.

**Conventions:**
- Portable types: JSON (JSONB on Postgres), `Uuid`, lists stored as JSON arrays.
- Money is **integer rupees**, and wages are **monthly** rupees (`*_month_inr`).
- Storage keys look like `{kind}/{owner_user_id}/{uuid}.{ext}`. Kind is `audio` or `photo`, and the extension must be on the allowlist. **Ownership is checked from the second segment**, so a student can only attach their own uploads.

---

## 11. Core domain rules (how the important pieces behave)

- **Eligibility (`services/rules.py`, `rules/SPEC.md`)** is three-valued JSON Logic.
  - Supported operators: `var`, `and`, `or`, `!`, `==`, `!=`, `<`, `<=`, `>`, `>=`, `in`. There is no type coercion (`"10" != 10`, `true != 1`).
  - A missing or null fact gives `UNKNOWN`. TRUE is `eligible`, FALSE is `no`, UNKNOWN is `maybe`.
  - For `maybe`, `ask_fact` picks one question: first a fact that alone can make the rule TRUE, then a fact whose answer changes the result, then the first missing fact (`facts_needed` order first). Candidate values come from the rule's literals.
  - `explain()` gives one human reason per top-level condition. **No LLM is involved in any decision.**
- **Career GPS (`services/scoring.py`):**
  - `score = 0.40·cosine(profile, career) + 0.25·demand (high 1.0, medium 0.6, low 0.2) + 0.20·reach + 0.15·min(wage_5y_month/40000, 1)`.
  - `reach` is 1.0 when cost, time and place all pass, 0.5 when one fails, and 0.1 otherwise. A missing value counts as passing.
  - Fits are the top 3 by score. Wildcards are the top 2 by `0.5·demand + 0.5·wage`, excluding the fits, the student's interests and `data/common_careers.json`.
- **Grounding (`services/grounding.py`):**
  - The LLM returns `{sentences: [{text, cites}]}`.
  - Any sentence without citations, or citing an id that was not retrieved, is dropped.
  - If nothing survives, the answer is "Abhi pata nahi, apne teacher se poochhte hain."
  - Future Self retrieves the career record, up to 3 matching courses and up to 2 exams.
- **Profile extraction (`services/profiles.py`):**
  - The validator keeps a skill only when its quote is a substring of the transcript (whitespace- and case-normalized) and its id exists. It keeps at most 8 skills and 3 interests.
  - If the AI is unavailable, the offline **skill tagger** (whole-word dictionary match, Hindi and English) is used instead.
  - The profile embedding is computed once on save.
- **Kahani (`services/kahani.py`):**
  - The topic checklist is interests, strengths, subjects, family_work, place, hopes.
  - With no answer and an empty history, the welcome question is returned (the first bank question for `interests`).
  - `history` is a JSON array of `{question, answer}`. If the last turn's answer is empty, the latest answer fills it.
  - The AI's question must target a missing topic, be at most 160 characters, and pass the caste/religion/money filter (whole words, Hindi and English). Otherwise a bank question is used.
  - The session is done when every topic is covered or after 8 turns. The AI may end it from 4 turns.
  - The response includes `source` (`llm` or `question_bank`).
- **Missions:**
  - A student submits an attempt. The client may send its own `id`, which makes retries idempotent.
  - `ai_check` is currently rule-based (photo present, voice or text present, enough photos).
  - On teacher approval:
    1. A VC is issued if the mission has a `skill_id`.
    2. Pay goes through `wallet.pay_for_mission`. A **minor** (or anyone without a dob) gets `credit` learning credits. An **adult** gets an `earning` followed by an immediate `payout`; if the payout fails, the earning stays payable.
- **Credentials:** Ed25519 over canonical JSON (sorted keys). `POST /credentials/verify` checks the credential exactly as presented, so changing any character makes it invalid.
- **Sync (`services/sync.py`):**
  - Events: `profile.facts_updated {facts}`, `mission_attempt.created {attempt_id, mission_id, photo_keys, audio_key, transcript}`, `application.created {target_type, target_id}`, `consent.granted {kind, granted_by, audio_key}`.
  - Unknown types are stored. Duplicates (same UUID) are reported, not reapplied.
  - Rejected events are recorded once, so a retry counts as a duplicate.
- **Content pack:** a zip of catalog tables changed since `?since=`, without embeddings, plus every prompt and the Kahani question bank and a `manifest.json`.
- **Door Openers:**
  1. The teacher invites a mentor by phone, creating the mentor user, a thread and a 6-character join code.
  2. The mentor verifies by OTP.
  3. On WhatsApp, the mentor sends `JOIN <code>` first.
  4. Inbound text and voice notes land in their most recent thread. Voice notes are downloaded into storage, and messages are deduplicated by `wa_message_id`.
  5. A student or teacher message is forwarded as text inside the 24-hour window, and as the `hello_world` template outside it.
- **Teacher modules:**
  - Processing runs in the background: transcribe the audio if there's no transcript, split it into 1–6 lessons with quizzes (AI, or rule-based split with fill-in-the-blank questions), then translate to Marathi (BHASHINI, else AI, else skipped).
  - Status moves through `draft`, `processing`, `ready` (or `failed` with `process_error`), then `published`.
  - When a sale completes, the teacher's wallet gets an `earning`.
- **Facilitator flags:** `no_profile`, `pending_approval`, `talent` (5 or more skills, or 2 or more approved missions), `scholarship_unclaimed`, `needs_fact`.
- **Admin:**
  - When a change request is approved, the row is upserted after validation. A scheme gets `version + 1`; a career's embedding is cleared.
  - `reminders/run` texts students about eligible or maybe schemes whose deadline falls within N days and that they haven't applied to.

---

## 12. AI and voice (decisions from `docs/ai_voice_plan.md`)

- **Demo languages:** Hindi and English only. `/kahani/next` accepts `hi` and `en`.
- **The phone sends audio, and the server sends text back.**
  - The server does speech-to-text with **faster-whisper** inside it (`pip install -e "server[asr]"`; `ASR_MODEL=large-v3-turbo`, or `small` on weak machines). The model loads on first use.
  - Groq Whisper and BHASHINI are backups.
  - If faster-whisper isn't installed, the chain skips to the backups. If none is configured, the response is 503.
- **The AI is swappable** with `LLM_PROVIDER` (`fake`, `local` or `groq`). It always goes through `llm.complete_json`, which strips PII, caches the result, retries once on invalid JSON, and raises `LLMUnavailable` so the caller falls back. Tests use `fake`.
- **The phone speaks replies** with its own TTS (`flutter_tts`). Only the first Kahani welcome question is pre-recorded.
- **Offline:** the app uses the backup bank from the content pack, saves audio to the outbox, and sends it on reconnect. The server can then ask 1–2 follow-up questions.
- **Kahani never asks about caste, religion or income.** Those belong only in Haq, with consent.

---

## 13. Architecture rules (do not break)

- **Rules decide, the LLM explains.** Eligibility comes only from JSON Logic evaluated per `rules/SPEC.md`. The Python and Dart evaluators must agree on every test vector.
- **Grounded only.** Every LLM sentence cites retrieved ids, or it is dropped.
- **One LLM interface:** `complete_json(task, prompt, schema)`. Never call Groq, Ollama or vLLM from anywhere else.
- **Every AI feature has a deterministic fallback.** Never add an LLM-only path.
- **External services go only through `app/providers.py`.** Each needs a dev/mock implementation, so the server keeps running with an empty `.env`.
- **REST and sync share logic.** An endpoint and its outbox event call the same service function.
- **Idempotent sync:** events are keyed by client UUID. Hub relay plus direct sync must never duplicate.
- **Hotspot hub:**
  - Discover it via nsd (`_kaabil._tcp`) only, never a hard-coded IP (Android 11+ randomizes the hotspot subnet).
  - Run it as a foreground service.
  - Bind the student's HTTP client to the Wi-Fi network.
- **Embeddings:** career vectors are precomputed (by seed, or lazily once), and profile vectors are computed on save. Never embed per request.
- **Payments** go through `payments.py` only, in test modes only. `PAYOUT_PROVIDER=mock` stays until RazorpayX is confirmed.
- **`kaabil_core` stays pure Dart**, and `partner_web` depends only on it (plus pure-web packages: go_router, shared_preferences, url_launcher).
- **Partner portal privacy:** partner screens never show student names, phones or photos. Attempts and applicants appear as `Student •a1b2`. The portal never creates accounts (`create:false`) and refuses student and teacher roles.
- **App UX conventions (from the design):**
  - Every screen has a `ListenButton` (or a mic), and every label is bilingual through `app.bi(hi, en)` or `app.t(hi, en)`.
  - Status is always an icon plus a word (`StatusTag`, `StageBar`), never colour alone. Touch targets are at least 44 px.
  - Data screens use `Loader` (spinner, error with retry, sign-out on 401); empty data gets an honest `EmptyState`, never invented numbers.
  - Every write a student or teacher makes goes through the outbox (`app.queue`, `app.saveFacts`), so it survives being offline.
  - State classes that need `AppState` in `dispose()` mix in `AppStateRef`.
  - New screens go in `lib/features/<area>/` and in `router.dart`.
- **Portal UX conventions:**
  - Every data view uses `AsyncView` (spinner, error with retry, and sign-out on 401).
  - Money goes through `formatInr`. Statuses use `StatusChip.forStatus`. Pages use `PageBody`.
  - New pages go in `lib/pages/` and in both `router.dart` and the `navItems` in `shell.dart`.

---

## 14. Contracts and conventions

- `infra/openapi.yaml` and `infra/supabase/migrations/0001_init.sql` are **generated**.
  - Never edit them by hand. Change `app/schemas` or `app/models`, then run `export_openapi` or `gen_schema_sql`.
  - `tests/test_health.py` fails if either is stale.
- **Contract freeze:** frozen at noon on day 1. After that, contract changes go through workstream A, the integration lead.
- **New schema changes after `0001`** get a new numbered migration file. Regenerating `0001` is fine until it has been applied to the shared Supabase project.
- **Data files:**
  - In the CSVs, list columns (`skill_ids`, `career_ids`, `synonyms`) are `;`-separated, booleans are `true`/`false`, and dates are ISO.
  - Every scheme has `source_url` and `last_checked`, and its rule is checked against the official notice.
  - `data/common_careers.json` holds the ids excluded from wildcards.
- **Ids:** catalog ids are short slugs (`nmmss`, `textile_designer`). User-generated rows use UUIDs.
- **Secrets:** never commit them. Use test keys only.

---

## 15. Privacy and security

- **Consent:** voice consent is recorded on first launch (`consents`, via the `consent.granted` sync event or `POST /consent`). There is a guardian flag for users under 18.
- **Phones:** stored only as an HMAC hash (`users.phone_hash`, for lookup) and Fernet ciphertext (`users.phone_enc`, for sending).
  - **No response schema may expose either.** Minors never see mentor numbers, and a test checks this.
- **PII before AI:** PII (phones, Aadhaar-like 12-digit numbers, emails) is stripped centrally inside `complete_json` before any LLM call.
- **Audit log:** sensitive actions go to `audit_log`: login, consent, approvals, credentials, payouts, mentor invites and opt-in, admin reviews, reminders. Never put PII in `detail`.
- **Unknown age counts as a minor:** credits only, never a payout.
- **Signatures:** webhooks are signature-checked, and local upload URLs are HMAC-signed and expire after 15 minutes.
- **Prod secrets:** `ENV=prod` refuses to start with dev secrets.

---

## 16. Testing guide

- Run `cd server && pytest`. Every test gets a **fresh app on its own in-memory SQLite** database, and no keys or network are needed.
- **Fixtures in `tests/conftest.py`:**
  - `settings`, `app`, `client`, `db`, `providers`.
  - `people`: a school with a teacher (`teacher`) and their class, holding a minor student `student` ("Pooja", born 2010) and an adult student `adult` (born 2004). Also `teacher2` (no class), `outsider`, `partner`, `partner2` and `admin`. Each person has `.headers` (bearer token), `.id` and `.phone`.
  - `catalog`: a **synthetic** set of skills, careers, courses, an exam and schemes (a copy of NMMSS, `girls_bonus`, `college_only`). This is not real data.
  - Helpers: `set_facts(db, user_id, **facts)`, and `StubLLM(*json_replies)`, which records `.prompts`.
- **Stub external services by swapping providers**, for example:
  - `app.state.providers.llm = StubLLM(...)`
  - `app.state.providers.asr = [FakeAsr()]`
  - `app.state.providers.whatsapp = Stub(...)`
  - `app.state.providers.payments = ...`
- **Writing tests:**
  - Test through HTTP for endpoints, and call the function directly for pure logic.
  - Every new endpoint needs at least a happy-path test, a permission test and an error-code test.
- **Rule test vectors:** `data/gold_profiles.json` (`{"facts", "expected": {scheme_id: result}}`) and `data/maybe_cases.json` (`{"scheme_id", "facts", "ask_fact"}`). The tests run automatically once these files are non-empty, and the Dart evaluator must pass the same vectors.

---

## 17. Recipes

**Add an endpoint:**
1. Add the Pydantic models in `app/schemas/`.
2. Write the logic as a service function in `app/services/`.
3. Add a thin route in the right router, using `StudentDep`, `TeacherDep`, `require_roles(...)` and so on. Call `db.commit()` at the end.
4. Add tests.
5. Run `python -m scripts.export_openapi`.
6. Update section 9 of this file and the change log.

**Add an external service:**
1. Write the adapter in `app/services/` with a `name` and, where relevant, a `configured` property. Include a dev/mock implementation.
2. Wire it in `providers.py` and add its settings to `config.py` and `infra/.env.example`.
3. Raise a specific error that the router turns into `unavailable(...)` (503).
4. Update section 8.

**Add a sync event type:**
1. Write a handler in `services/sync.py: HANDLERS` that reuses the same service function as the REST endpoint.
2. Validate the payload with `ValueError`.
3. Test the duplicate and rejected cases, and document it in section 11.

**Add or fix data:**
1. Edit the files in `data/`.
2. Run `python -m scripts.seed`, which validates every scheme rule.
3. For live changes, use `POST /admin/change-requests`, then approve it with `POST /admin/review/{id}`.

**Change the DB schema:**
1. Edit `app/models/`.
2. Run `python -m scripts.gen_schema_sql`, or add `0002_*.sql` once `0001` has been applied to Supabase.
3. Update section 10.

**Change rule semantics:**
1. Update `rules/SPEC.md` first.
2. Update `services/rules.py` and `packages/kaabil_core/lib/rules.dart` in the same change, and add test vectors.

---

## 18. Demo data

- `python -m scripts.seed --demo` and `demo_reset` create a **synthetic** Pune district: 3 schools, 6 classes, 60 students, 4 teachers, 5 mentors, 3 partners and 1 admin.
- Demo phones (OTP `123456` in dev):

| Who | Phone |
|---|---|
| Pooja (student) | `+919000000001` |
| Teacher 1 (Pooja's teacher, Phone B) | `+919000100001` |
| Gram Panchayat Velhe (partner) | `+919000200001` |
| Ravi, cousin (mentor) | `+919000300001` |
| Admin | `+919000090001` |

- **What `demo_reset --beat N` replays:**

| From beat | Server state added |
|---|---|
| 2 | Pooja's profile |
| 6 | the mission is posted |
| 7 | the attempt is approved, with credits |
| 8 | the mentor is invited, verified and opted in |
| 10 | the teacher module is published and bought (Rs 19) |

- `demo_reset` refuses to run with `ENV=prod`.

---

## 19. Workstreams (owners assigned on day 1)

| | Scope | Owner |
|---|---|---|
| A | Backend, platform, payments, Metabase, deploy, `demo_reset`, integration lead | TBD |
| B | Flutter app, `kaabil_core`, student screens, Drift + outbox | TBD |
| C | Voice (faster-whisper, Vosk on phone, BHASHINI), hotspot hub, WhatsApp/SMS, teacher mode screens | TBD |
| D | AI (LLM provider, profile, Kahani, scoring, Future Self), VC, teacher modules, both rule evaluators | TBD |
| E | Data, partner portal, field test, pitch deck | TBD |

Contributors so far: manusingh 090 (repo owner `manusingh090`), JagdeepSingh13 (AI and voice plan, PR #1), iam-jsingh (merged PR #1).

---

## 20. Checklist upkeep

- When an item in `docs/CHECKLIST.md` meets its definition of done (merged, CI green), tick it in the same commit.
- A partly finished item stays unticked, with a *started:* note saying what exists and what is missing. Code that hasn't run against a live service counts as *started*.
- The progress table at the top is generated. Recount it whenever you tick items.

---

## Change log

Newest first.

- 2026-11-17: Voice models and Profile Agent prototype (`voice_models&profiler_agent/`, NikPihu):
  - Standalone Python app (FastAPI + plain web UI) with Conversation, Judges brief and Live bench tabs; not connected to `server/` or `app/` yet.
  - Benchmarks speech-to-text (Shruti, Whisper-small, Vosk, Sarvam, ElevenLabs) and text-to-speech (Piper, Kokoro, Supertonic, Indic-TTS, Parler, MMS, Sarvam, ElevenLabs) in Hindi, Marathi and English inside a 2 GB resident-memory cap; results in its `JUDGES_BRIEF.md`.
  - Profile Agent: OpenRouter LLM proposes field values, code decides (doubts, contradictions, read-back); tested on 6 simulated students.
  - It covers Marathi and on-device voice, which differ from section 12's current decisions (Hindi + English, `flutter_tts`); those decisions are unchanged here.

- 2026-11-07: Student and teacher app built (`app/`) from the "Kaabil UI Concepts" design:
  - Screens: login, welcome (consent, guardian for minors), Home with voice intent, Kahani, Kaabil Card, Career GPS with plan and future self, Haq with one-question maybes, Gaon Missions with photo and voice proof, Wallet with credential QR, Teacher mode with undo, settings.
  - Offline: cached GETs (`OfflineClient`) and a persistent outbox (mission attempts with uploads, `profile.facts_updated`, `application.created`, teacher reviews).
  - `kaabil_core`: student models (`student.dart`), app API methods (multipart Kahani and ASR, signed uploads with the dev-storage host rewrite, sync, plan, wallet, teacher review, download); `Attempt` gained `missionId` and `photoKeys`.
  - `app` now needs Dart ^3.8; added the web platform and Android permissions. 9 app tests.
- 2026-11-07: Starter data and AI setup (JagdeepSingh13):
  - `data/`: 41 skills (Hindi, English and Hinglish synonyms), 16 careers (wages, costs and demand are rough estimates to verify), 10 ITI courses, 1 exam, `common_careers.json`.
  - `docs/ai_setup.md`: how to run Ollama, faster-whisper and bge-m3 on a GPU machine.
  - `scripts/ai_smoke_test.py`: end-to-end check of speech, Kahani, Kaabil Card, careers and Future Self.
  - Future Self template no longer prints "None hours" when a course has no hours.

- 2026-11-07: Partner types:
  - `users.partner_type` (panchayat, ngo, employer) plus server-defined capabilities (`app/core/roles.py`), returned in `UserOut.capabilities` and enforced by `require_capability`. A panchayat cannot post openings; an employer cannot post missions.
  - New `GET /missions/templates` (5 tasks in `data/missions.json`) and `GET /partner/talent-pool` (counts only, k ≥ 3).
  - Admin account creation requires `partner_type`.
  - The portal now differs per type: menu, wording, colour, dashboards, NGO outreach camp mode, panchayat templates, employer talent pool.
  - Fixed a null-user build error when a session expires.
  - 78 operations, 81 server tests. `0001_init.sql` regenerated (not yet applied).
- 2026-11-07: Partner portal built (`partner_web`):
  - Screens: login, dashboard, missions, openings with rule builder, scheme checker, credential verify (public `#/check`), catalog, suggest a fix, admin review queue and tools, settings.
  - `kaabil_core` gained the typed `KaabilApi` client, models and formatters.
  - Server: `GET /skills` and `POST /auth/verify` `create` flag (76 operations, 76 tests).
  - CI now also runs `flutter test` for `app` and `partner_web`; `partner_web` needs Dart ^3.8.
- 2026-11-07: Rewrote CLAUDE.md in detail:
  - Added project overview, current status, git workflow, file and service map, the settings table, endpoint map with roles, data model, core domain rules, testing guide, recipes and demo data.
  - Corrected the hook status: the script exists, but `.claude/settings.json` registration is pending.
- 2026-11-07: Merged the AI and voice plan into the server:
  - `LLM_PROVIDER=fake|local|groq` through one OpenAI-compatible client, and `ASR_PROVIDER=local|groq|bhashini` (faster-whisper in-process via `server[asr]`).
  - `POST /kahani/next` implemented to the plan's contract, with the backup question bank in `server/app/prompts/kahani_questions.json`, which ships in content packs.
  - `openapi.yaml` regenerated (75 operations); 75 tests.
- 2026-11-07: Server built (design in `docs/server-design.md`):
  - 19 routers, 74 operations, 29 tables, 68 tests.
  - `openapi.yaml` and `0001_init.sql` are now generated.
  - Added rules: deterministic AI fallbacks, providers-only external access, shared REST and sync logic.
  - `rules/SPEC.md` now defines `ask_fact` selection; `.env.example` rewritten with dev defaults.
- 2026-11-07: AI and voice plan (`docs/ai_voice_plan.md`, PR #1 by JagdeepSingh13):
  - Added `POST /kahani/next` to the contract.
  - Added `ASR_PROVIDER`, `ASR_MODEL`, `ASR_DEVICE`, `LLM_PROVIDER` and `LLM_BASE_URL` to `.env.example`.
  - Added the AI and voice section.
- 2026-11-07: Created:
  - The two-file CLAUDE.md scheme, the sync rule, the SessionStart sync hook script and the CI `claude-md` check.
  - Layout matches plan v2; Android and web platform folders generated.
