# Kaabil PoC checklist

Source: `Kaabil_PoC_Plan_v2.pdf`. Last updated: 2026-11-07. Author: manusingh 090.

**How to use:** tick `- [x]` when an item meets its definition of done (merged to `main`, CI green, demoed at a checkpoint). Partly finished items stay unticked and carry a *started:* note. Workstreams: **A** backend/platform · **B** Flutter app · **C** voice/devices/messaging/teacher · **D** AI and trust · **E** data/partner portal/field test.

## Progress

<!-- PROGRESS:START -->
| Section | Done | Total | |
|---|---:|---:|---|
| 0. Planning and repo setup | 17 | 22 | `████████░░` 77% |
| 1. Pre-work (Day 0: accounts and paperwork, no code) | 0 | 25 | `░░░░░░░░░░` 0% |
| 2. Workstream A: Backend and platform | 26 | 37 | `███████░░░` 70% |
| 3. Workstream B: Flutter app | 8 | 25 | `███░░░░░░░` 32% |
| 4. Workstream C: Voice, devices, messaging, teacher mode | 6 | 30 | `██░░░░░░░░` 20% |
| 5. Workstream D: AI and trust | 23 | 31 | `███████░░░` 74% |
| 6. Workstream E: Data, partner portal, field test | 6 | 28 | `██░░░░░░░░` 21% |
| 7. Data collection (plan section 7) | 1 | 2 | `█████░░░░░` 50% |
| 8. Demo readiness (8-minute story) | 2 | 13 | `██░░░░░░░░` 15% |
| 9. Verification (plan section 12) | 4 | 13 | `███░░░░░░░` 31% |
| 10. Deliverables (end of day 5) | 0 | 7 | `░░░░░░░░░░` 0% |
| **Overall** | **93** | **233** | **40%** |
<!-- PROGRESS:END -->

---

## 0. Planning and repo setup

- [x] Plan reviewed and revised to v2 (`Kaabil_PoC_Plan_v2.pdf`)
- [x] Monorepo created with the v2 layout (`packages/kaabil_core`, `app`, `partner_web`, `server`, `rules`, `data`, `infra`, `docs`)
- [x] Git initialised on `main`, author set to manusingh 090
- [x] GitHub repo `manusingh090/kaabil` created (private) and pushed
- [x] Apache 2.0 `LICENSE` (Copyright 2026 manusingh 090)
- [x] `README.md` first draft: modules, layout, setup, working rules
- [x] `.gitignore`, `.gitattributes` (LF), `.editorconfig`
- [x] CI workflow written (`.github/workflows/ci.yml`: server pytest, kaabil_core analyze/test, Flutter analyze for app and partner_web)
- [x] CI confirmed green on GitHub Actions (runs for `507ac36`, `6c61f41`, `168536e` all passed)
- [x] Flutter SDK 3.47.9 installed on manusingh 090's laptop (`C:\src\flutter`, on PATH)
- [x] Android platform folder generated for `app/` (org `in.kaabil`)
- [x] Web platform folder generated for `partner_web/`
- [x] `flutter analyze` clean and widget tests passing for `app/` and `partner_web/`; `dart analyze` clean for `kaabil_core`
- [x] Server tests passing locally (`/health`, all 19 routers registered)
- [x] Team `CLAUDE.md` (shared, committed): layout, commands, architecture rules, contracts, sync rule, change log
- [x] `CLAUDE.local.md.example` template for personal instructions; `CLAUDE.local.md` gitignored
- [x] CI `claude-md` job: structural changes fail without a `CLAUDE.md` update (`[skip claude-md]` escape hatch)
- [ ] SessionStart sync hook registered in `.claude/settings.json` (*started:* `.claude/hooks/claude-md-sync-check.sh` written; settings file still to add)
- [ ] Every member has created their own `CLAUDE.local.md` (1 of 5: manusingh 090)
- [ ] Teammates added as GitHub collaborators
- [ ] Branch protection on `main` (require passing CI)
- [ ] Owners assigned to workstreams A–E

## 1. Pre-work (Day 0: accounts and paperwork, no code)

Every item needs a yes/no answer by the evening before day 1.

- [ ] Groq API key created
  - [ ] Free-tier limits confirmed for the chosen LLM
  - [ ] Free-tier limits confirmed for the Whisper speech-to-text model
  - [ ] Second Groq key as a rate-limit backup
- [ ] BHASHINI (ULCA) registration done and a test ASR call works
- [ ] Supabase project created
  - [ ] Phone auth enabled
  - [ ] Test phone numbers return `123456`
  - [ ] pgvector extension enabled
  - [ ] Storage buckets for audio and photos
- [ ] Razorpay test account (Payment Gateway) with test keys
- [ ] RazorpayX test mode for payouts: **yes / no** (if no, the mock payout provider is the plan of record)
- [ ] Meta WhatsApp Cloud API test number
  - [ ] Demo mentor's phone added as one of the 5 allowed recipients
  - [ ] Webhook verify token chosen
- [ ] Exotel or Twilio trial, with demo phones verified as recipients
- [ ] Test phones
  - [ ] 2 GB Android 8 phone in developer mode
  - [ ] Android 11+ phone in developer mode
- [ ] Field test site (school or NGO) confirmed
- [ ] Written consent from parents and the school for 6 to 8 students (voice recording and data use)
- [ ] Flutter toolchain on all 5 laptops (1 of 5 done: manusingh 090)
  - [ ] Android SDK command-line tools installed (missing on manusingh 090's laptop)
  - [ ] Android licences accepted (`flutter doctor --android-licenses`)
- [ ] Hosting picked: Oracle free tier VM (4 GB+ RAM) or team laptop + Cloudflare Tunnel

---

## 2. Workstream A: Backend and platform

### Day 1: Foundations
- [x] Monorepo and CI files
- [ ] Supabase schema migrated (all tables in section 4 of the plan) (*started:* `infra/supabase/migrations/0001_init.sql` generated from the models, 29 tables; not yet applied to the Supabase project)
  - [x] users, schools, classes, enrolments, consents, skills, profiles
  - [x] careers, courses, exams, schemes, plans
  - [x] missions, mission_attempts, credentials
  - [x] mentors, threads, messages, listings, applications, nominations
  - [x] modules, lessons, purchases, wallet_ledger, events, audit_log (+ llm_cache, change_requests)
- [ ] `infra/openapi.yaml` complete and **frozen by noon** (*started:* full contract generated from the server, 78 operations incl. `/kahani/next`; team review + freeze pending)
- [ ] Prism mock server live from `openapi.yaml`
- [ ] Auth: `POST /auth/otp`, `POST /auth/verify` through Supabase (test numbers return `123456`) (*started:* endpoints + JWT done and tested with the dev OTP provider; Supabase OTP adapter written, not yet run against a live project)
- [x] Consent: `POST /consent`, `GET /consent` (+ revoke)
- [x] Uploads: `POST /uploads/sign` (signed Storage URLs) (local storage tested; Supabase Storage adapter written, untested live)
- [x] FastAPI app: 19 routers, 78 operations, settings with dev defaults and prod secret checks (`docs/server-design.md`)
- [x] `infra/.env.example` lists every key
- [x] `server/Dockerfile` and `infra/docker-compose.yml` (api + Metabase)
- [ ] Metabase image pinned to an exact tag

### Day 2: P0 core
- [x] `POST /sync/events`: batch upsert by event UUID (idempotent; hub relay for own students)
- [x] `GET /content-pack?since=`: zip delta of careers, courses, exams, schemes, skills, prompts
- [x] Missions API: `GET/POST /missions`, `POST /missions/{id}/attempts`, `POST /attempts/{id}/approve`
- [x] Listings and applications: `GET/POST /listings`, `POST /applications`, `GET /me/applications`
- [x] Wallet API: `GET /wallet`

### Day 3: P0 complete, P1 start
- [x] Credentials: `POST /credentials/issue`, `GET /credentials/verify/{id}`, `GET /me/credentials` (+ `POST /credentials/verify` for presented VCs)
- [x] Mentors and threads: `POST /mentors/invite`, `POST /mentors/verify`, `GET/POST /threads/{id}/messages`
- [ ] `payments.py`: Razorpay checkout order creation (*started:* mock checkout done and tested; Razorpay orders adapter written, untested against test keys)
- [x] `POST /webhooks/razorpay` updates `purchases` (signature verified)
- [x] `POST /wallet/payout` via RazorpayX test mode or mock provider (mock; RazorpayX raises until configured)
- [x] `demo_reset --beat N` resets every demo beat (ran to beat 10 against the synthetic demo district)

### Day 4: P1 complete
- [x] Beckn adapter: `POST /beckn/search`, `POST /beckn/on_search` (unsigned for the PoC)
- [x] Admin review queue: `GET /admin/review-queue`, `POST /admin/review/{id}`
- [ ] Metabase district dashboard: students onboarded, scholarships found, applications, missions, money unlocked
- [ ] Deployed to VM + Cloudflare Tunnel (public HTTPS for webhooks)

### Day 5: Harden and ship
- [ ] Secrets only in `.env` (none in repo or APK)
- [x] PII stripped before every LLM call (central, inside `complete_json`)
- [x] Audit log written for sensitive actions
- [x] Test: no student-token response contains a mentor phone (phones only as hash + Fernet ciphertext)
- [ ] Final deploy
- [ ] README final, with 5-command setup

---

## 3. Workstream B: Flutter app

### Day 1: Foundations
- [x] `packages/kaabil_core` created (pure Dart, `rules.dart` interface)
- [ ] Dart API client generated from `openapi.yaml` into `kaabil_core` (*started:* hand-written typed `KaabilApi` + models cover every portal and app endpoint, with unit tests)
- [x] App shell with Material 3 theme
- [x] 3-button home: Know me, Plan my path, Find money (plus ask-by-voice, scheme badge, newest mission)
- [x] go_router routes and app state set up (ChangeNotifier `AppState` + `AppScope` instead of Riverpod, same as the portal)
- [ ] i18n: Hindi, Marathi, English strings (*started:* every screen is Hindi + English with a toggle; Marathi and string files pending)
- [ ] Drift tables (SQLCipher) for every table marked * in the data model
- [ ] Runs on the 2 GB phone against the Prism mock

### Day 2: P0 core
- [ ] Kahani flow (voice stories → transcript → profile) (*started:* screen done and checked live with typed answers through `/kahani/next` and `/profile/extract`; recorded-voice path not yet run against real ASR)
- [ ] Kaabil Card: 5 skills, each with the student's own quote (*started:* card built (tap a skill to see its quote, remove it, WhatsApp share, QR); starter skills now in `data/`; not yet checked live with them)
- [x] Haq screens: eligible / maybe / no, reasons, documents, deadline, source link
- [x] "Maybe" asks the single `ask_fact` question and re-evaluates (tap, type or voice; answer saved via `profile.facts_updated`)
- [ ] Outbox table + workmanager sync to cloud (*started:* persistent outbox with client UUIDs in `shared_preferences`; Drift table and workmanager pending)
- [x] Sync on connectivity regain + "Sync now" button

### Day 3: P0 complete
- [ ] Career GPS: 3 fits + 2 wildcards compared on time, cost, income, odds (*started:* screen built; starter careers now in `data/`, not yet checked live with them)
- [ ] Plan screens: weekly plan with real courses and exam dates (*started:* timeline with tickable tasks and exam milestones built; needs course and exam data)
- [ ] Mission capture offline (photo + voice in airplane mode) (*started:* photos + voice note + text queued in the outbox and uploaded on reconnect (unit-tested); not yet tried in airplane mode on a phone)
- [ ] Credential card with QR code (*started:* Wallet and Kaabil Card show a QR of `verify_url`; no credential in the demo until skills exist)
- [ ] Mentor threads UI (voice messages, teacher-visible)

### Day 4: P1
- [x] Wallet and learning credits screen
- [ ] Listings browse and apply flow
- [ ] Exam countdowns and plan progress tracking (*started:* plan task ticks and scheme "days left" done; exam countdown screen pending)
- [ ] Performance pass on 2 GB phone: cold start < 5 s, memory < 300 MB

### Day 5
- [ ] Bug fixes from field test
- [ ] Signed release APK (student + teacher modes)

---

## 4. Workstream C: Voice, devices, messaging, teacher mode

### Day 1: Foundations
- [ ] vosk_flutter with Hindi (~42 MB) and Indian English (~36 MB) models transcribing on device
- [ ] Model download/packaging script (models stay out of git)
- [ ] faster-whisper speech-to-text inside the server, `ASR_PROVIDER=local` (`docs/ai_voice_plan.md`) (*started:* provider written with lazy model load and backup chain; not yet run on real Hindi audio)
- [ ] BHASHINI ASR service working (`services/bhashini.py`) (*started:* ULCA pipeline adapter written, not verified with a live key)
- [ ] BHASHINI TTS service working (*started:* adapter written, not verified with a live key)
- [ ] Audio chunker: split on silence into chunks of 30 s or less
- [x] `POST /speech/asr`, `POST /speech/tts` (fallback chain tested with stub providers)

### Day 2: P0 core
- [ ] Audio prompts recorded in Hindi and Marathi
- [ ] Confirm-back UI with tap alternatives
- [ ] Voice wired into Kahani (*started:* recording sent to `/kahani/next`, questions spoken with flutter_tts; not yet run with real audio)
- [ ] Groq Whisper fallback (`services/asr_fallback.py`) (*started:* adapter written, untested with a live key)

### Day 3: Hub and teacher mode
- [ ] Hub server: shelf on port 8787 inside an Android foreground service
- [ ] nsd discovery (`_kaabil._tcp`), no hard-coded IP
- [ ] Student HTTP client bound to the Wi-Fi network
- [ ] Two phones syncing via hub on Android 8
- [ ] Two phones syncing via hub on Android 11+
- [ ] Hub forwards outbox to cloud when online
- [x] Teacher mode: roster (plus approve / send back with undo and evidence photos)
- [ ] Teacher mode: talent flags
- [ ] Teacher mode: nominate (`POST /nominations`) (*started:* server endpoint done; app screen pending)
- [ ] Teacher mode: shared device PIN switch
- [x] `GET /teacher/class`, `GET /teacher/flags` (+ class creation and enrolment endpoints)

### Day 4: P1
- [x] WhatsApp bridge: `GET/POST /webhooks/whatsapp`, mentor-first join code flow (server side, signature checked; not yet run against the Meta test number)
- [x] Inbound voice notes downloaded into Storage and shown in the right thread
- [x] `hello_world` template ping outside the 24 h window
- [ ] SMS reminders (Exotel or Twilio trial) (*started:* `POST /admin/reminders/run` done and tested with the console provider; Exotel/Twilio adapters untested)
- [ ] Missed call reminders
- [ ] Teacher lesson recording screen

### Day 5
- [ ] Voice fixes from field test
- [ ] Marathi polish

---

## 5. Workstream D: AI and trust

### Day 1: Foundations
- [x] `services/llm.py: complete_json(task, prompt, schema)` calling Groq, validated JSON (retry on invalid JSON; Groq client untested with a live key)
- [x] LLM cache keyed by `sha256(task + prompt)`
- [x] Profile prompt v1 written (`server/app/prompts/profile.txt`)
- [ ] Career embeddings (bge-m3) precomputed by script (*started:* seed precomputes with the hashing embedder; bge-m3 path via `server[ml]` untested)
- [x] Rule evaluator spec written (`rules/SPEC.md`)

### Day 2: P0 core
- [x] `POST /kahani/next`: adaptive next question (AI) with checklist + sensitive-topic guard and the backup question bank (`docs/ai_voice_plan.md`)
- [x] Swappable AI: `LLM_PROVIDER=fake|local|groq` (local = Ollama/vLLM via OpenAI-compatible client; untested against a live model)
- [x] `POST /profile/extract` live, plus `GET/PUT /profile/me`
- [x] Profile validator: quotes are transcript substrings, ids exist
- [x] Profile embedding computed once on save
- [ ] Offline skill tagger (dictionary match on transcript) (*started:* server-side tagger done and used as the LLM fallback; on-device Dart tagger pending)
- [x] Career scoring: 0.40 cosine + 0.25 demand + 0.20 reach + 0.15 wage
- [x] `reach()` and wildcard selection as defined in the plan
- [x] `GET /careers/recommend`
- [x] Plan builder: `POST /plan`
- [x] Python evaluator (`services/rules.py`) implemented (`ask_fact` selection now specified in `rules/SPEC.md`)
- [ ] Dart evaluator (`kaabil_core/lib/rules.dart`) implemented (*started:* interface and types only)
- [x] `POST /eligibility/check` with `ask_fact`
- [ ] Both evaluators pass 60 of 60 (40 gold profiles + 20 maybe cases)

### Day 3: P0 complete
- [x] VC issue and verify (`services/vc.py`, PyNaCl Ed25519)
- [x] Future Self: `POST /future-self/ask` with retrieval (template fallback when `LLM_PROVIDER=fake` or the LLM fails)
- [x] Grounding validator: drop uncited sentences; fallback line if nothing survives
- [ ] Mission AI photo check (*started:* rule-based evidence check fills `ai_check`; vision model pending)

### Day 4: P1
- [x] Teacher module processing: micro lessons
- [x] Teacher module processing: quiz
- [x] Teacher module processing: Marathi translation (BHASHINI, else LLM; skipped when neither is configured)
- [x] `POST /modules`, `POST /modules/{id}/process`, `POST /modules/{id}/buy`
- [x] LLM response caching in place for all tasks
- [ ] Cached demo answers for every LLM/ASR demo beat
- [ ] Prerecorded offline Future Self answers for the top 20 careers

### Day 5
- [ ] Prompt fixes from field test

---

## 6. Workstream E: Data, partner portal, field test

### Day 1
- [ ] 15 scheme rules (*started:* 1 of 30, NMMSS)
- [ ] 20 gold profiles
- [ ] 80 careers
- [ ] Skill dictionary v1
- [ ] LLM-assisted extraction script running

### Day 2
- [ ] 30 scheme rules, each checked against its official notice
- [ ] 40 gold profiles + 20 "maybe" cases
- [ ] 150 careers (at least 50 vocational or non-STEM)
- [ ] 300 courses, 20 exams
- [ ] Seed script for demo users
- [x] Partner portal skeleton (Flutter web shell on `kaabil_core`)

### Day 3
- [x] Partner portal: log in as panchayat, NGO, employer (OTP, login-only; students/teachers refused)
- [x] Partner portal: post missions (live student preview; attempts tracked without student identities)
- [x] Partner portal: post listings (apprenticeships, internships, jobs) with a plain-language eligibility rule builder
- [x] Partner portal extras: dashboard, scheme checker, credential verify (also public), catalog, suggest a fix, admin review queue + tools, settings
- [x] Per-organisation portals: panchayat (village tasks + templates, scheme help, gram sabha deadlines), NGO (outreach camp tally), employer (openings, privacy-safe talent pool, verify candidate); server-enforced capabilities
- [ ] 8 pm internal demo 1 of the full P0 path
- [ ] P1 cut order applied if P0 is not solid

### Day 4
- [ ] Field test with 6 to 8 consented students and 2 teachers
  - [ ] Baseline survey
  - [ ] Time to first profile measured
- [ ] Field test data loaded into the dashboard
- [ ] Feature freeze at the 8 pm checkpoint

### Day 5
- [ ] Field test report (`docs/field_test_results.md`) with real baseline numbers
- [ ] Pitch deck with real numbers
- [ ] Full 8-minute demo run at noon (stopwatch)
- [ ] Full 8-minute demo run at 4 pm (stopwatch)
- [ ] 3-minute backup demo video recorded

---

## 7. Data collection (plan section 7)

| Dataset | Target | Done | File |
|---|---|---|---|
| Schemes and scholarships | 30 | 1 | `data/schemes.json` |
| Careers | 150 (50+ vocational) | 16 | `data/careers.csv` (16 starter rows; wages, costs and demand are rough estimates to verify) |
| Courses | 300 | 10 | `data/courses.csv` (10 ITI trades; hours not filled) |
| Exams | 20 | 1 | `data/exams.csv` (Maharashtra ITI admission; dates not filled) |
| Apprenticeship listings (Pune) | 30 | 0 | `data/listings_seed.csv` (headers only) |
| Skill dictionary | 300 terms | 41 skills (~250 terms) | `data/skills_dictionary.csv` (Hindi, English and Hinglish synonyms) |
| Mission templates | 5 | 5 | `data/missions.json` (served by `GET /missions/templates`) |
| Gold eligibility profiles | 40 | 0 | `data/gold_profiles.json` |
| "Maybe" cases | 20 | 0 | `data/maybe_cases.json` |
| Demo users | 1 district, 3 schools, 6 classes, 60 students, 4 teachers, 5 mentors, 3 partners | 0 | seed script |

- [x] Data files created with the agreed columns
- [ ] Every scheme has `source_url` and `last_checked` (*NMMSS `source_url` is still a TODO*)

---

## 8. Demo readiness (8-minute story)

- [x] Demo script outline (`docs/demo_script.md`)
- [ ] Beat 1, Know me: 3 min Hindi voice → Kaabil Card with 5 quoted skills
- [ ] Beat 2, Future Self: voice question → grounded Hindi answer
- [ ] Beat 3, Plan my path: 3 fits + 2 wildcards → weekly plan
- [ ] Beat 4, Find money: eligible schemes + one "maybe" flips + SMS reminder
- [ ] Beat 5, Gaon Mission: posted from laptop, captured offline in airplane mode
- [ ] Beat 6, Classroom sync: hotspot hub sync, teacher approves
- [ ] Beat 7, Proof of Skill: QR credential verified on laptop, payout shown
- [ ] Beat 8, Door Opener: WhatsApp voice note appears in thread
- [ ] Beat 9, Teacher earns: lesson → micro lessons + quiz + Marathi, bought at Rs 19
- [ ] Beat 10, District dashboard
- [x] `demo_reset --beat N` works for every beat (server state; phones' seed data still to do)
- [ ] Cached fallback answer for every LLM/ASR beat (used if live call takes > 6 s)

---

## 9. Verification (plan section 12)

- [ ] Rules: 60 of 60 in pytest and `dart test`, every `ask_fact` matches
- [x] API: every router covered with a seeded DB (81 tests, in-memory SQLite)
- [ ] API: contract tests compare responses to the OpenAPI schema (*started:* responses are typed by `response_model` and a test fails if `openapi.yaml` is stale)
- [ ] Grounding: 20 Future Self questions, all surviving sentences cite retrieved ids
- [ ] Voice: WER logged for Vosk, BHASHINI, Whisper (20 Hindi + 10 Marathi sentences + one 5-min lesson)
- [ ] Offline + hub: airplane-mode flow syncs via hub, no duplicate events in Postgres (Android 8 and 11+)
- [x] Credentials: valid, then invalid after one character changes
- [x] Payments: Razorpay test webhook updates `purchases` (signed test payload)
- [x] Payouts: `wallet_ledger` written with the right provider
- [ ] Messaging: WhatsApp test voice note lands in the right thread (*started:* passes with a stubbed Cloud API; real test number pending)
- [ ] Performance: cold start < 5 s, Career GPS < 4 s online, memory < 300 MB on 2 GB phone
- [ ] Usability: 70% of field-test students finish a profile in 3 minutes unaided
- [ ] End to end: 8-minute demo run twice on day 5, including one `demo_reset` recovery

---

## 10. Deliverables (end of day 5)

- [ ] Signed APK (student + teacher modes)
- [ ] Partner portal URL (*started:* portal builds as a static site with `flutter build web`; not deployed yet)
- [ ] Public GitHub repo, Apache 2.0, README with 5-command setup, OpenAPI docs at `/docs`, `rules/SPEC.md` *(started: repo exists but is private; license, draft README and SPEC done)*
- [ ] District dashboard (Metabase) with seeded and field-test data
- [ ] 3-minute backup demo video
- [ ] Field test report with real baseline numbers
- [ ] Pitch deck
