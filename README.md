# Kaabil

Voice-first career, scholarship and earning companion for rural students, built by Team Cache Me (Army Institute of Technology, Pune) for the Citi India Hackathon: *Reimagining Education & Economic Empowerment for Rural India*.

Author: **manusingh 090**

Plan of record: `Kaabil_PoC_Plan_v2.pdf` (5 day PoC, workstreams A–E).

## Modules

| Module | What it does |
|---|---|
| Discover: Kahani, Future Self | Voice profile → Kaabil Card; grounded "future self" answers |
| Learn: Career GPS | 3 fits + 2 wildcards, weekly plan with real courses and exams |
| Opportunity: Haq engine | Scholarship/scheme eligibility from JSON Logic rules (eligible / maybe / no) |
| Prove: Gaon Missions | Paid local missions, offline capture, teacher approval, verifiable credential |
| Connect: Door Openers, listings | Verified mentors, voice threads, apprenticeships and internships |
| Facilitator + teacher modules | Teacher mode, hotspot hub sync, lessons sold through the marketplace |

## Repo layout

```
packages/kaabil_core/  pure Dart: models, generated API client, rules.dart (shared by app + partner_web)
app/                   Flutter Android app (student + teacher modes)
  lib/features/        discover, future_self, learn, haq, missions, mentors, listings, teacher, modules, wallet
  lib/platform/        db (Drift), sync, voice, hub (shelf + nsd + foreground service)
partner_web/           Flutter web partner portal (depends only on kaabil_core)
server/                FastAPI backend: app/routers, app/services, app/workers, app/prompts, scripts, tests
rules/                 SPEC.md for the three-valued rule evaluator + shared test vectors
data/                  schemes, careers, courses, exams, listings, skills, gold profiles, missions
infra/                 docker-compose, Supabase migrations, Metabase export, openapi.yaml, .env.example
docs/                  architecture, API, field test results, demo script
```

## Setup

Prerequisites: Python 3.11, Flutter 3.x (stable), Docker.

```bash
pip install -e "server[dev]"                          # backend + test deps
cd server && python -m scripts.seed --demo            # SQLite dev DB + synthetic demo district (OTP 123456)
uvicorn app.main:app --reload                         # API on :8000, docs at http://localhost:8000/docs
pytest                                                # 75 tests, no keys needed
cd ../app && flutter pub get && flutter run           # Android app
```

The server runs with **no keys at all**: SQLite, dev OTP `123456`, deterministic AI fallbacks, local file storage, mock payments and console SMS. Copy `infra/.env.example` to `infra/.env` and fill in Supabase, Groq, BHASHINI, Razorpay and WhatsApp keys to switch each real service on. To run the API and Metabase in Docker, use `docker compose -f infra/docker-compose.yml up --build`. The server design is in [docs/server-design.md](docs/server-design.md).

## Claude Code setup (every member)

There are two instruction files:

- **`CLAUDE.md`** is committed and shared by the whole team. It holds the layout, commands, contracts and architecture rules.
- **`CLAUDE.local.md`** is gitignored and personal. Create yours once with `cp CLAUDE.local.md.example CLAUDE.local.md` and fill it in.

**Sync rule:** every major or structural change updates `CLAUDE.md` in the same commit, and CI's `claude-md` job enforces this. Run `git pull` before each Claude session, and restart Claude after a pull that changed `CLAUDE.md`. A SessionStart hook warns you when your checkout is behind.

## Working rules

- `infra/openapi.yaml` is the contract. It is frozen at noon on day 1; changes after that need the integration lead (workstream A).
- **Rules decide, the LLM explains.** Eligibility comes only from `data/schemes.json` evaluated per `rules/SPEC.md`, identically in Python and Dart.
- **Grounded only.** Every LLM sentence cites a retrieved record id, or it is dropped.
- Merge to `main` only with passing CI. APKs are built at every 8 pm checkpoint.

## License

Apache License 2.0. See [LICENSE](LICENSE). Copyright 2026 manusingh 090.
