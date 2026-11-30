# Kaabil

**A voice-first app that helps rural students find what they are good at, prove it on real paid work, plan a realistic career and claim the scholarships they qualify for, in Hindi, Marathi or English.**

Team Cache Me, Army Institute of Technology, Pune · Citi India Hackathon 2026 · Problem statement: *Reimagining Education & Economic Empowerment for Rural India*.

![Kaabil app: Home in Hindi, the Kaabil Card with Proofs of Skill, Near me in Marathi, a mentor signing a mission with the Proof Checker, a mentor's students](docs/images/app_screens.png)

## The problem

Rural students have talent but no path. ASER 2023 "Beyond Basics" (34,745 rural youth aged 14 to 18):

- **13.8%** of rural boys aim for the army. Aspirations are narrow because exposure is narrow.
- Only **5.6%** take any vocational course.
- Scholarships and schemes sit on several portals, mostly in English and full of forms, so eligible students never apply.

## What Kaabil does

One Flutter app; the login role decides the view.

**Students** (Home, in Hindi, Marathi or English):

| Tile | What happens | Status |
|---|---|---|
| **Know me** | A short spoken chat (name, age, studies, place, then up to 5 questions about daily life) becomes a skills profile and a **Kaabil Card** with a QR code. It is read back before saving and is shareable at once; mentors vouch for skills on it. | Built |
| **Plan my path** | Every career that fits, found by meaning (vector search) in a checked catalogue of 59 paths, with first steps. For 55 paths: cost, scholarships, net cost, starting pay and when it pays back, as charts, every figure with its source. | Built |
| **Find money** | Each scholarship checked rule by rule against its official text, with the clause quoted; a rules engine can veto the AI. Missing documents are listed, and **Fill a form** fills any fillable PDF from the profile. | Built (English forms) |
| **Village Missions** (Gaon ke kaam) | Paid local jobs that employers post by WhatsApp voice note. The student says they are interested, the employer accepts, the student sends a photo of the work, and the employer confirms it: a **Proof of Skill** on the Kaabil Card. | Built (WhatsApp sandbox) |
| **Near me** | A map of nearby colleges and ITIs (with net cost per path), mentors, openings and village jobs. | Built (demo data) |
| **Mentors** | Join a mentor's group; group and one-to-one chat with voice notes, translated for each reader; buy short modules from mentors. | Built (payment simulated) |
| **Alerts** | A bell with scheme deadlines (7, 3, 1 and 0 days before), new missions, job and mentor updates, in the student's language. | Built (in the app, no push) |

**Mentors** (replaced the teacher view on 2026-11-28): My students (everyone in their groups and chats, with where each stands), Missions to sign (CSR missions with the Proof Checker's advice; ₹100 per mission: ₹70 to the student, ₹10 to the mentor, ₹20 to Kaabil, written to a ledger), Jobs (organisations' openings and WhatsApp jobs; refer mentees) and My modules (sell short courses; 80% to the mentor, 20% to Kaabil). Payouts are simulated.

**Employers** (a village shop or farm): send a voice note on WhatsApp, check the drafted vacancy and publish it, accept or decline interested students, and confirm the photo of the work.

### Why it's different

1. **Proof of Skill from Gaon Missions.** Real paid work from village shops and farms, confirmed by the employer or mentor, goes on the Kaabil Card. Proof, not advice.
2. **A mentor network where everyone gains.** The student earns money and a credential, the mentor earns per signed mission and from modules, the employer gets a checked worker, and CSR funders see every rupee traced to a verified mission.
3. **Proof Checker.** Every work photo is checked for place (photo GPS or the phone's location against the site), time, reuse (another student's photo or an old one) and signs of AI, before anyone signs. It only advises; a person decides.
4. **Voice first.** The student speaks; Kaabil reads it back before saving. The agents work in simple English and translation happens at the edges, so prompts and guardrails are written once.
5. **Jobs by WhatsApp voice note.** A shopkeeper posts a job with one voice note: no app, no form.
6. **Real cost of courses.** Fees, scholarships, net cost and payback for 55 career paths, each figure marked official or estimate, with its source.

Also: **eligibility you can trust** (Rahul, B.Com by distance learning, is "likely" for the Central Sector Scholarship to the AI, but the "regular course only" rule vetoes it, so he sees "not eligible" with the clause), and **amounts, dates and links always come from the database**, never from the AI.

## How it works

![System architecture](docs/images/system_architecture.png)

```
Student speaks (हिंदी / मराठी / English)
  → Hear: speech to text, translate to simple English          (Sarvam)
  → Guide picks a workflow → Profile, Career or Eligibility agent (LangGraph, models through OpenRouter)
       each agent: structured output, quote checks, its own guardrails
       shared: rules engine, MongoDB with vector search
  → Say: translate back (scheme names locked), text to speech    (Sarvam)
  → answer in the student's language
Also in the backend: Proof Checker (work photos), Form mapper (fills any PDF),
Voice to job (WhatsApp voice note → draft vacancy), Translator (every screen),
and a worker for daily alerts and WhatsApp jobs.
```

| Part | Choice |
|---|---|
| App | Flutter, one app with student, mentor and employer views (runs in Chrome today) |
| Backend | FastAPI, layered as controller, service, repository; JWT login with roles; a second worker process for alerts and jobs |
| Agents | LangGraph; MongoDB checkpoints so a conversation survives restarts |
| Models (OpenRouter) | Nemotron 3.5 Super VL for the agents, Perplexity Decider Flash for the Guide, Qwen3 30B as backup, Qwen2.5-VL for photo checks, BGE-M3 embeddings for search by meaning |
| Voice and translation (Sarvam) | `saaras:v4` speech to text, `sarvam-translate:v1` into English, `mayura:v1` into Hindi and Marathi, `bulbul:v3` text to speech |
| WhatsApp | Vonage sandbox (or Twilio) with an inbox on Vercel (`whatsapp_webhook/`); FFmpeg for voice notes |
| Data | MongoDB (Atlas Local in development): vector search, map search (2dsphere) and encrypted files (AES-256-GCM in GridFS). 59 career paths (cost data for 55), 4 schemes copied word for word from official text, 8 CSR missions, 16 institutes and village sites around Satara, Pune and Nashik |
| Observability | LangSmith tracing of every graph step and model call, with personal details redacted |
| Quality | ruff, strict mypy, 669 server tests (MongoDB included, model calls mocked), Dart client and Flutter tests, CI on every push and PR |

More detail: [docs/architecture.md](docs/architecture.md) · agents and guardrails: [docs/KAABIL.md](docs/KAABIL.md) · one conversation end to end: [server/LANGGRAPH.md](server/LANGGRAPH.md) · API and data: [server/README.md](server/README.md).

## Run it locally

You need [uv](https://docs.astral.sh/uv/) (Python 3.12), Docker, Flutter 3.50+, and an OpenRouter API key. A Sarvam API key is optional (voice, and Hindi and Marathi on every screen); without it you can type, OpenRouter translates what you type, and text from the catalogues and agents stays in English.

```bash
# 1. Backend
cd server
cp .env.example .env            # add OPENROUTER_API_KEY (and SARVAM_API_KEY for voice)
uv sync
docker compose up -d            # MongoDB with vector search (mongodb-atlas-local, about 1 GB the first time)
uv run --env-file .env python -m scripts.seed_users scripts/seed_users.example.json
uv run --env-file .env python -m scripts.seed_careers        # careers with vectors
uv run --env-file .env python -m scripts.seed_schemes        # scholarships with vectors
uv run --env-file .env python -m scripts.seed_career_money   # cost, pay and payback data
uv run --env-file .env python -m scripts.seed_missions       # CSR missions
uv run --env-file .env python -m scripts.seed_places         # map: institutes, districts, village sites
uv run --env-file .env python -m scripts.seed_mentors        # organisations, mentors, groups, openings
uv run --env-file .env python -m scripts.seed_demo           # demo logins (below)
uv run --env-file .env python -m scripts.seed_showcase       # Sneha, the full demo student
uv run --env-file .env uvicorn kaabil.main:app --reload      # API docs at http://localhost:8000/docs
uv run --env-file .env python -m kaabil.worker               # optional: daily alerts and WhatsApp jobs

# 2. App (new terminal)
cd app
flutter pub get
flutter run -d chrome -t lib/main_profile.dart --dart-define=KAABIL_API=http://localhost:8000
```

Log in with any phone number and the prototype code `1234`, or tap a demo login on the login screen:

| Role | Phone | Who |
|---|---|---|
| Student | 9000000001 | Priya Jadhav: B.Com year 2; card, plan, Meena's group, one mission approved, a job accepted |
| Student (full demo) | 9000000010 | Sneha Patil: B.Sc year 1; two Proofs of Skill, five paths with cost charts, scholarships, alerts |
| Mentor | 9800020004 | Meena Jadhav: six students, a mission photo to sign, jobs to refer, two modules |
| Employer | 9000300001 | Gupta Kirana (Limb): published jobs on the map, Priya accepted for one |

There is no teacher login any more, and partner accounts (such as Gram Panchayat Velhe, 9000200001) have no view in the app yet. The demo walk-through is in [docs/demo_script.md](docs/demo_script.md). For the WhatsApp vacancy demo, follow [server/WHATSAPP_JOBS.md](server/WHATSAPP_JOBS.md) (Vonage sandbox, the Vercel inbox, registering the shopkeeper).

Checks: `uv run ruff check . && uv run mypy && uv run pytest -q` in `server/`, `flutter analyze && flutter test` in `app/`, and `dart analyze && dart test` in `packages/kaabil_core/`.

## Repository map

| Path | What it is | Status |
|---|---|---|
| `server/` | FastAPI backend, agents, voice, worker, seeds, tests | **Current** |
| `app/lib/main_profile.dart`, `app/lib/profile/` | The student, mentor and employer app | **Current** |
| `packages/kaabil_core/` | Dart API client (`profile`, `career`, `career_money`, `money`, `forms`, `village_missions`, `employer_jobs`, `mentors`, `modules`, `near_me`, `notifications`) | **Current** (`teacher.dart` is old) |
| `whatsapp_webhook/` | Vercel inbox that receives WhatsApp voice notes from the Vonage sandbox | **Current** |
| `docs/` | Project source of truth, architecture, demo script, roadmap, design for the next features | **Current** |
| `voice_models&profiler_agent/` | Early prototype: on-device speech model benchmarks and first Profile and Career agents | Reference only |
| `app/lib/main.dart` and other `app/lib/` folders, `partner_web/`, `data/` | First proof of concept (older plan: SQL database, different module names) | **Old**, kept for reference, not used by the current system |

## Roadmap

Next up: an offline outbox in the app (the server already ignores repeated messages), an impact view for CSR funders reading the missions ledger, Hindi and Marathi forms, real payouts and a wider safety layer. The full plan is in [docs/ROADMAP.md](docs/ROADMAP.md) and the design for the next features in [docs/PLAN_NEXT.md](docs/PLAN_NEXT.md).

## Team

Manjeet Singh (lead; Flutter, backend) · Jagdeep Singh (backend, integrations) · Nikunj Santosh Tangle (AI agents, voice) · Diwansu Pilania (AI agents) · Ritika Gautam (UI/UX) · Mentor: Ravi Gupta, VP (Engineering Excellence).

Working with Claude Code: `CLAUDE.md` holds the shared team instructions; copy `CLAUDE.local.md.example` to `CLAUDE.local.md` for personal ones.

## License

Apache License 2.0. See [LICENSE](LICENSE).
