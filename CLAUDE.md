# Kaabil: team instructions for Claude Code

Shared project memory for **Team Cache Me**. It is committed, so every teammate's Claude starts from the same facts. Personal preferences go in `CLAUDE.local.md` (gitignored).

## Project context

The project itself (problem, solution, agents, guardrails, tech choices, team decisions, open questions) is in `docs/KAABIL.md`, loaded here:

@docs/KAABIL.md

Other docs:
- `docs/PROFILE_FLOW.md`: draft profile-building flow (screens, one turn end to end, LangGraph graph, saved state). Read it when working on the profile or the Guide.
- `docs/architecture.md`: system and agent diagrams from the Round 2 deck.
- `docs/demo_script.md`: the 5-step demo.

## Repo layout

```
CLAUDE.md, CLAUDE.local.md.example, README.md, LICENSE (Apache 2.0)
docs/                          KAABIL.md (source of truth), PROFILE_FLOW.md, architecture.md, demo_script.md, images/
server/                        backend (FastAPI + LangGraph + MongoDB). Rebuilt from scratch: schemas first
voice_models&profiler_agent/   Nikunj's standalone prototype: on-device speech benchmarks + a Profile Agent (see its README)
app/, partner_web/, packages/kaabil_core/   OLD Flutter app, portal and shared Dart package (earlier PoC); to be rebuilt
data/                          OLD starter data (earlier PoC); to be replaced
.github/                       CI (claude-md check, Dart/Flutter checks on the OLD apps)
.claude/hooks/                 SessionStart script: warns when CLAUDE.md on origin/main is newer
```

Anything marked OLD follows the earlier plan (SQL database, faster-whisper + BHASHINI, Hindi module names like Kahani / Haq / Career GPS, 3 + 2 careers). Don't build on it; `docs/KAABIL.md` wins.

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

- 2026-11-17: Removed the earlier PoC backend (`server/`, 19 routers on SQLAlchemy) and `infra/` (Supabase migrations, Metabase, old `openapi.yaml`, docker-compose). Dropped the server CI job until the new backend has tests; the `claude-md` check now watches `server/openapi.yaml`, `server/pyproject.toml` and `server/.env.example`.
- 2026-11-17: Docs reset to the new approach (Jagdeep Singh). Removed the earlier PoC docs (checklist, server design, AI and voice plan, AI setup, API notes, field test, rules spec). Added `docs/KAABIL.md` as the source of truth, `docs/PROFILE_FLOW.md`, the deck's diagrams, a new demo script and README. Rewrote this file; old code is marked OLD.
