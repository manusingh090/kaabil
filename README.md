# Kaabil

**A voice-first guide that helps rural students find what they are good at, a realistic path to a career, and the scholarships they qualify for, in Hindi, Marathi or English.**

Team Cache Me, Army Institute of Technology, Pune · Citi India Hackathon 2026 · Problem statement: *Reimagining Education & Economic Empowerment for Rural India*.

![Kaabil app: login, home, Know me chat, My paths, My scholarships](docs/images/app_screens.png)

## The problem

Rural students have talent but no path. ASER 2023 "Beyond Basics" (34,745 rural youth aged 14 to 18):

- **13.8%** of rural boys aim for the army. Aspirations are narrow because exposure is narrow.
- Only **5.6%** take any vocational course.
- Scholarships and schemes sit on several portals, mostly in English and full of forms, so eligible students never apply.

## What Kaabil does

A student taps a big button and talks, in their own language:

| | Button | What happens | Status |
|---|---|---|---|
| 1 | **Know me** | A short spoken chat (name, age, studies, place, then 5 questions about daily life) becomes a skills profile and a shareable **Kaabil Card**. It is read back before saving and is ready to share at once; mentors vouch for skills on it. | Built |
| 2 | **Plan my path** | Every career that fits, from a checked catalogue of 59 paths, with the training time, cost and pay shown as ranges with sources, and first steps. | Built |
| 3 | **Find money** | Each scholarship checked rule by rule against its official text, with the clause quoted. A rules engine can veto the AI. Missing documents are listed. | Built |
| | **Mentor view** | Mentors run groups with chats, sign their mentees' Village Missions, get alerts about them, refer them to jobs (organisations' openings and local jobs from WhatsApp) and sell short modules (payment simulated). Replaced the teacher view on 2026-11-28. | Built |
| 4 | **Village Missions** | Real village tasks with photo proof. The Proof Checker reads the photo's location, time and metadata, flags reused photos and signs of an AI-made photo, and an AI says whether it shows the task; the teacher signs. The student earns a Proof of Skill on the Kaabil Card and ₹70 (CSR-funded, every rupee in a ledger). | Built (payouts simulated) |

### Why it's different

- **Voice first, no forms.** The student speaks. The agents work in English, and translation happens only at the edges, so prompts and guardrails are written once and a new language is a config change.
- **Eligibility you can trust: AI judges, rules veto.** For example, Rahul is in B.Com year 2 by distance learning, in the 85th percentile, with a family income of ₹3 lakh. The AI rates him "likely" for the Central Sector Scholarship, but the "regular course only" rule vetoes it. Rahul sees "not eligible" with the exact clause, and then the schemes he *does* qualify for.
- **Amounts, dates and links come from the database, never from the AI.** Every claim cites an official source.
- **Proof, not advice.** Village Missions turn real village work into a mentor-signed Proof of Skill and money, and every rupee of CSR money is traced to a verified mission.
- **The mentor is the trust layer.** Mentors sign Village Missions, vouch for skills on the Kaabil Card and refer students to jobs; an alert goes to the student's mentor when the student sounds distressed or when the AI and the rules disagree.
- **Built for patchy internet.** Every message carries an id made on the phone, so a retry is never answered twice.

## How it works

![System architecture](docs/images/system_architecture.png)

```
Student speaks (हिंदी / मराठी / English)
  → speech to text, translate to simple English   (Sarvam)
  → Guide routes the message → Profile, Career or Eligibility agent (LangGraph)
       each agent: structured output, quote checks, its own guardrails
       shared tools: rules engine, MongoDB catalogue, LLMs through OpenRouter
  → translate back (scheme names locked), text to speech (Sarvam)
  → answer in the student's language
```

| Part | Choice |
|---|---|
| App | Flutter (one app, role-based views; runs in Chrome today) |
| Backend | FastAPI, layered as controller, service, repository; JWT login with roles |
| Agents | LangGraph with OpenRouter (open models, with a backup model); MongoDB checkpoints so a conversation survives restarts |
| Voice | Sarvam: `saaras:v4` speech to text, `sarvam-translate:v1` / `mayura:v1` translation, `bulbul:v3` text to speech |
| Data | MongoDB: profiles, cards, 59 career paths, 4 scholarship schemes copied word for word from official text, 8 Village Missions and the money ledger |
| Observability | LangSmith tracing of every graph step and model call, with personal details redacted |
| Quality | ruff, strict mypy, 315 server tests (MongoDB included, model calls mocked), Flutter tests, CI on every push and PR |

More detail: [docs/architecture.md](docs/architecture.md) · agents and guardrails: [docs/KAABIL.md](docs/KAABIL.md) · one conversation end to end: [server/LANGGRAPH.md](server/LANGGRAPH.md).

## Run it locally

For the WhatsApp vacancy demo, use the [Vonage setup and laptop handoff guide](server/WHATSAPP_JOBS.md). It covers connecting the worker to the team's Vercel inbox, registering the shopkeeper and checking the published job from a student account.

You need [uv](https://docs.astral.sh/uv/) (Python 3.12), Docker, Flutter 3.50+, and an OpenRouter API key. A Sarvam API key is optional (voice and Hindi/Marathi replies); without it you can type, and OpenRouter translates.

```bash
# 1. Backend
cd server
cp .env.example .env            # add OPENROUTER_API_KEY (and SARVAM_API_KEY for voice)
uv sync
docker compose up -d            # local MongoDB
uv run --env-file .env python -m scripts.seed_users scripts/seed_users.example.json
uv run --env-file .env python -m scripts.seed_careers
uv run --env-file .env python -m scripts.seed_schemes
uv run --env-file .env python -m scripts.seed_missions
uv run --env-file .env uvicorn kaabil.main:app --reload    # API docs at http://localhost:8000/docs

# 2. App (new terminal)
cd app
flutter pub get
flutter run -d chrome -t lib/main_profile.dart --dart-define=KAABIL_API=http://localhost:8000
```

Log in with any phone number and the prototype code `1234`. `python -m scripts.seed_demo` adds one ready-made login per role (student Priya, mentor Meena, partner, admin); there is no teacher login any more. The 5-step demo is in [docs/demo_script.md](docs/demo_script.md).

Checks: `uv run ruff check . && uv run mypy && uv run pytest -q` in `server/`, and `flutter analyze && flutter test` in `app/`.

## Repository map

| Path | What it is | Status |
|---|---|---|
| `server/` | FastAPI backend, agents, voice, tests | **Current** |
| `app/lib/main_profile.dart`, `app/lib/profile/` | The student and mentor app | **Current** |
| `packages/kaabil_core/` | Dart API client (`src/profile.dart`, `career.dart`, `money.dart`, `teacher.dart`) | **Current** (some older parts) |
| `docs/` | Project source of truth, architecture, demo script, roadmap | **Current** |
| `voice_models&profiler_agent/` | Early prototype: on-device speech model benchmarks and first Profile and Career agents | Reference only |
| `app/lib/main.dart` and other `app/lib/` folders, `partner_web/`, `data/` | First proof of concept (older plan: SQL database, different module names) | **Old**, kept for reference, not used by the current system |

## Roadmap

Next up: an offline outbox in the app, an impact view for CSR funders (reading the missions ledger), and a wider safety layer. The full plan and priorities are in [docs/ROADMAP.md](docs/ROADMAP.md).

## Team

Manjeet Singh (lead; Flutter, backend) · Jagdeep Singh (backend, integrations) · Nikunj Santosh Tangle (AI agents, voice) · Diwansu Pilania (AI agents) · Ritika Gautam (UI/UX) · Mentor: Ravi Gupta, VP (Engineering Excellence).

Working with Claude Code: `CLAUDE.md` holds the shared team instructions; copy `CLAUDE.local.md.example` to `CLAUDE.local.md` for personal ones.

## License

Apache License 2.0. See [LICENSE](LICENSE).
