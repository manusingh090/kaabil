# Kaabil agents: LangGraph + LangChain

**Read this first** before you change or add an agent. It describes how the agents run, what every agent must follow, and where the per-agent notes are. It is kept up to date: any change to the graph, the state, a contract, a prompt or a model setting updates this file or the agent's own file **in the same commit**, with a line in the Change log.

| Agent | Deck module | Notes | Status |
|---|---|---|---|
| Guide (router) | all three chat workflows | [agents/guide.md](agents/guide.md) | planned, phase 1 |
| Profile Agent | Know me | [agents/profile.md](agents/profile.md) | prototype works (`voice_models&profiler_agent/proto/agent.py`); LangGraph port in phase 2 |
| Career Agent | Plan my path | [agents/career.md](agents/career.md) | prototype works (`voice_models&profiler_agent/career/`); LangGraph port in phase 3 |
| Eligibility Agent | Find money | [agents/eligibility.md](agents/eligibility.md) | contracts only |
| Proof Checker | Village Missions | [agents/proof_checker.md](agents/proof_checker.md) | contracts only |
| Connector | Door Openers | [agents/connector.md](agents/connector.md) | contracts only |
| Teacher Helper | Teacher view | [agents/teacher_helper.md](agents/teacher_helper.md) | contracts only |
| Data Updater | background, weekly | [agents/data_updater.md](agents/data_updater.md) | contracts only; `career/ingest.py` in the prototype is the pattern |

Agent names come from the deck and `docs/KAABIL.md`; don't rename them without asking the team.

---

## 1. One chat turn

The app sends one student message per HTTP request and gets the reply in that response (`docs/PROFILE_FLOW.md` §3). The graph runs **once per message**; it does not pause with `interrupt()`. A checkpointer saves the state after each run and loads it on the next, by `thread_id`.

```
app -> POST /chat/turn (audio or text, lang, thread_id, message_id, button?)
  -> services/voice_service.py   speech to text, translate to simple English
  -> checkpointer loads GuideState for thread_id   (MongoDB; in memory in tests)
  -> graph run:

     START -> guide --distress-------------> alert_teacher -> END
                    |-unclear route--------> ask_choice (3 buttons) -> END
                    |-profile active/button> PROFILE subgraph -> END
                    |-career active/button-> CAREER subgraph -> END
                    '-eligibility----------> ELIGIBILITY subgraph -> END

  -> checkpointer saves the state; reply translated and spoken
  -> HTTP response {reply, audio, stage, progress, cards?}
```

The Proof Checker, Connector, Teacher Helper and Data Updater are **not** in the chat graph. The app or a weekly job calls them directly; each is its own small graph or a single structured call.

## 2. State

`graph/state.py` → `GuideState` (a Pydantic model; LangGraph accepts it as `StateGraph(GuideState)`).

| Keys | Owner | Meaning |
|---|---|---|
| `thread_id`, `student_id`, `message_id`, `lang`, `message`, `button`, `action` | backend (input) | this turn's message, already in simple English |
| `decision`, `active_agent`, `stage` | Guide | Decider answers, who is working, what the app shows next |
| `profile` (`ProfileWork`) | Profile Agent | fields, doubts, locked fields, questions asked, last question, read-back |
| `career` (`CareerWork`) | Career Agent | cards shown, excluded paths, feedback |
| `eligibility` (`EligibilityWork`) | Eligibility Agent | facts waiting for read-back, results |
| `reply`, `alert_teacher` | whoever ran last (output) | English reply for the backend to translate; teacher alert flag |

Rules:
- A node returns a dict with **only the keys it changes**.
- An agent writes only its own keys plus `reply` / `stage`.
- Moving or renaming an input/output key: tell the backend members (see `graph/__init__.py`).

## 3. How LangGraph is used

- `StateGraph(GuideState)`. Each agent with more than one step is a **subgraph** added as one node, so the top graph stays the routing picture above.
- **Routing is code**, in conditional edges (`add_conditional_edges`), using the Decider's numbers and the thresholds in `graph/decider.py`. No LLM picks the next node.
- **Checkpointer.** `InMemorySaver` in tests; `MongoDBSaver` (`langgraph-checkpoint-mongodb`) for real use. A student can stop today and continue tomorrow on the same `thread_id`.
- **Repeats.** The same `message_id` sent twice (offline queue retry) returns the stored reply; the backend checks this before running the graph.

## 4. How LangChain is used: models through OpenRouter only

Every LLM call goes through **OpenRouter** with one key, `OPENROUTER_API_KEY`. No provider SDK (OpenAI, Anthropic, Google…) is called directly; `langchain-openai`'s `ChatOpenAI` is used only as an OpenAI-compatible client pointed at `https://openrouter.ai/api/v1`.

| File | Job |
|---|---|
| `integrations/llm.py` | `chat_model(id)`, `with_fallbacks(id, fallbacks)`, `structured(schema, id, fallbacks)`, `UsageTracker` (seconds, tokens, OpenRouter cost per call) |
| `core/config.py` → `LLMSettings` | which model id each agent uses, read from the environment |
| `services/agent_models.py` → `AgentModels` | `models.structured("career", CareerAnswerOut)` builds the runnable for that agent's role; the graph is handed this object, and tests hand it a fake |

**Switch a model:** change one setting in `server/.env`; no code change.

```
KAABIL_LLM_DEFAULT=nvidia/nemotron-3.5-super-vl:free     # every role without its own setting
KAABIL_LLM_CAREER=anthropic/claude-haiku-5.5             # any OpenRouter model id
KAABIL_LLM_CAREER_FALLBACK=qwen/qwen3.8-flash,nvidia/nemotron-3.5-super-vl   # tried in order on failure
KAABIL_LLM_CAREER_REASONING=off                          # off | low | medium | high
```

Roles: `guide`, `profile`, `career`, `eligibility`, `proof_checker`, `connector`, `teacher_helper`, `data_updater`.

**Structured output.** Every agent call returns one of the Pydantic contracts in `integrations/agents/*.py` via `.with_structured_output(schema, method="json_schema")`. Fallback models get the same structured wrapper, so the caller always receives the same type. Code then validates and applies the rules (§5).

**Picking a model:** run the agent's quality check (each agent file, "Tests") with the new id before switching. Known per-model quirks are in §7.

## 5. Rules every agent follows

1. **Agents see simple English only.** Translation happens in `services/voice_service.py` at the edges. Names, places and numbers are locked through `services/glossary.py`, and numbers are made speakable with `services/numwords.py`.
2. **The LLM proposes, code decides.** The LLM writes text and judges meaning. Code applies thresholds, limits, routing, saving and every hard rule. When they disagree on something unclear, a person (the teacher) checks.
3. **Amounts, dates and links never come from the LLM.** They come from MongoDB / the checked catalogue. Contracts have no field for them, and code strips any the LLM writes into free text.
4. **Read-back before acting.** Facts the student said (numbers, names, class, income) are read back in their language and confirmed before any rule uses them (`Fact.confirmed`).
5. **Quotes or it didn't happen.** A "why" or a criterion judgement carries the student's words or the official clause. Code checks that the quote really exists.
6. **Distress stops everything.** The Guide checks every message. Above the threshold: a calm reply, no more questions, alert the teacher.
7. **Safety layers around every agent** (planned, from KAABIL.md):
   - Granite Guardian screens input for prompt tricks.
   - Presidio hides personal details before storage.
   - Free OpenRouter models may keep prompts, so only fictional data is used with `:free` models.
8. **Layering** (`tests/test_layers.py`): `integrations` may import only `integrations` and `shared`. Settings reach the graph through `services/agent_models.py`.

## 6. Adding a new agent

1. Write its output contract (Pydantic) in `integrations/agents/<name>.py`. Leave no field for amounts, dates or links.
2. Add its role to `AGENT_ROLES` in `core/config.py`. Document `KAABIL_LLM_<ROLE>` in `server/.env.example`.
3. If it is a chat workflow:
   - add its `<Name>Work` to `GuideState`
   - add a route choice to `graph/decider.py`
   - add a subgraph node and an edge from the Guide
4. Code the rules as plain functions next to it (`services/<name>/`). Test them without an LLM.
5. Write `integrations/agents/<name>.md` with the same headings as the others. Add it to the table at the top of this file.
6. Tests: routing and rules with a fake model (no key needed); a quality replay with a real model, reported in the agent's file.
7. Update `CLAUDE.md` if the structure changed (CI checks), and the Change log below.

## 7. Before you build on this (notes for future AI sessions)

**Read in this order:**
1. this file
2. `docs/KAABIL.md` §3–4 (the agents and guardrails)
3. `docs/PROFILE_FLOW.md` (the turn and the graph)
4. `graph/state.py` and `graph/decider.py`
5. the agent's own `.md`
6. its contract `.py`

**Never break:**
- one graph run per message
- routing in code
- no LLM numbers in replies
- read-back before rules
- English-only agents
- the layering test
- no keys or student data in the repo

**Run the checks** (same as CI), in `server/`:

```bash
uv run pytest
```

```bash
uv run ruff check . && uv run ruff format --check .
```

```bash
uv run mypy
```

**Known pitfalls (learned the hard way in the prototype):**
- **OpenRouter `:free` models:**
  - They return 404 if the request asks for `provider.data_collection: deny`; `llm.extra_body` drops it for `:free` ids.
  - They have a daily request limit (429 `free-models-per-day`). Without credits, testing stops for the day.
- **Reasoning:**
  - Reasoning "low" on free models often returns an **empty reply**, so the default is off.
  - Some models refuse "off" (`openai/gpt-5-mini`: 400 "Reasoning is mandatory"); set `KAABIL_LLM_<ROLE>_REASONING=low` for them.
- **`max_tokens`:**
  - A long structured answer (8 career cards) needs 4,000+ tokens; too few cuts the JSON off mid-way.
  - A low-credit account also caps `max_tokens` (402 "can only afford N").
- **Empty strings:** some models send `""` for an empty optional field instead of null (seen with `qwen/qwen3.8-flash` on `ProfileTurnOut`), and the contract's `min_length=1` then rejects the whole reply. Contracts should turn `""` into `None` (phase 2).
- **Free models drop what the student said they want.** The Career Agent guarantees a path the student named in code.
- **Parsing class and year:** "B.A. 2nd year" was once read as "Class 2". Match degree words before ordinals.
- **Contradictions:** a value that only adds detail ("55%" → "around 55%", "Class 12" → "Class 12 Commerce") is a refinement, not a contradiction (`_refines` in the prototype).
- **Model availability on OpenRouter** (checked 2026-11-19):
  - Sarvam-105B (the team's planned main LLM) and `pplx-decider-flash` (the Guide's Decider in PROFILE_FLOW) are not in OpenRouter's model list.
  - The Decider may be a separate OpenRouter "Decisions" API, to check in phase 1. Until then, the Guide's questions can be answered by a structured call on any model.

## Change log

| Date | Change | Why |
|---|---|---|
| 2026-11-19 | `integrations/llm.py` (OpenRouter-only LangChain client, fallbacks, structured output, usage tracker); `LLMSettings` in `core/config.py`; `services/agent_models.py`; this README and one `.md` per agent; `langgraph`, `langchain-core`, `langchain-openai`, `langgraph-checkpoint-mongodb` added. | Phase 0 of the LangGraph plan: switch models by setting, document every agent before building. |
