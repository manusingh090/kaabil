# Kaabil

A voice-first app in the student's own language (Hindi, Marathi or English) that helps rural students find what they are good at, a realistic path to income, and the scholarships they are owed.

Team Cache Me, Army Institute of Technology, Pune. Citi India Hackathon 2026, problem statement *Reimagining Education & Economic Empowerment for Rural India*.

## Read first

| Doc | What it covers |
|---|---|
| [docs/KAABIL.md](docs/KAABIL.md) | The project: problem, solution, modules, agents and guardrails, money model, tech choices, open questions. **Source of truth.** |
| [docs/architecture.md](docs/architecture.md) | System and agent diagrams from the Round 2 deck |
| [docs/PROFILE_FLOW.md](docs/PROFILE_FLOW.md) | Draft: how a student builds their profile by voice, turn by turn |
| [docs/demo_script.md](docs/demo_script.md) | The 5-step demo |

## Modules

| Module | What it does | Agent |
|---|---|---|
| Voice profile | A 3 to 4 minute spoken story becomes a skills profile and a Kaabil Card, verified by the teacher | Profile Agent |
| Career options | Every career that fits, with time, cost, income and entry route | Career Agent |
| Eligibility check | Each scholarship criterion judged with its clause; rules check hard limits; missing documents listed | Eligibility Agent |
| Village Missions | Real village tasks with photo proof, teacher-signed, earn a Proof of Skill credential and ₹70 | Proof Checker |
| Door Openers | Verified mentors, apprenticeships and jobs from the student's area, on a masked, teacher-copied chat | Connector |
| Teacher view | Class summaries, approvals, talent alerts, own modules | Teacher Helper |

## Repo status

The backend is being rebuilt on FastAPI + LangGraph + MongoDB. Login and the Guide/Profile workflow are implemented; [server/LANGGRAPH.md](server/LANGGRAPH.md) explains the OpenRouter setup and a full profile conversation. The app can build against [server/openapi.json](server/openapi.json). Career and Eligibility remain future workflows. `app/`, `partner_web/`, `packages/kaabil_core` and `data/` follow the old plan and will be rebuilt. `voice_models&profiler_agent/` is the earlier standalone voice and Profile Agent prototype.

## Claude Code setup

- `CLAUDE.md` is committed and shared by the team.
- `CLAUDE.local.md` is personal and gitignored: `cp CLAUDE.local.md.example CLAUDE.local.md`, then fill it in.

## License

Apache License 2.0. See [LICENSE](LICENSE).
