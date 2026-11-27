# Guide, Profile and Career through OpenRouter

The first student workflow is implemented. The Guide uses OpenRouter's **Decisions API** with Perplexity Decider Flash. The Profile Agent uses **structured chat completions** with an open LLM. Both clients use the same `OPENROUTER_API_KEY`.

## Start locally

From `server/` (macOS or Linux shell; on Windows PowerShell use `Copy-Item .env.example .env` for the copy):

```bash
uv sync --locked
[ -f .env ] || cp .env.example .env
```

Put your key in `.env`:

```dotenv
OPENROUTER_API_KEY=your-key-here
```

The default models are `~perplexity/pplx-decider-flash-latest`, `nvidia/nemotron-3.5-super-vl`, and `qwen/qwen3-30b-a3b-instruct-2507` as the Profile fallback. Change `OPENROUTER_DECIDER_MODEL`, `OPENROUTER_PROFILE_MODEL`, or `OPENROUTER_FALLBACK_MODEL` to select other supported models. An empty fallback disables it. Available Perplexity versions can be checked at `https://openrouter.ai/api/v1/models?output_modalities=decisions`; the Profile model needs `structured_outputs` support.

Start local MongoDB and the API:

```bash
docker compose up -d
uv run --env-file .env uvicorn kaabil.main:app --reload
```

Open `http://localhost:8000/docs`. Login and health remain available without an OpenRouter key; chat returns a clear 503 until the key is set. MongoDB is required by the HTTP server.

For an English console experiment without MongoDB or FastAPI:

```bash
uv run --env-file .env python -m scripts.try_profile
```

The console keeps its profile in memory. Use `/chat/turn` to persist a confirmed profile and queue a teacher check.

## Try a complete profile through the API

1. Call `POST /auth/verify` with `{"phone":"+919800000001","code":"1234","lang":"en"}`. This is the existing development login. Copy `access_token` into Swagger's **Authorize** dialog.
2. Call `POST /chat/turn` with flat form fields: `message_id` (a fresh UUID), `lang=en`, `action=start`, `button=profile`. Leave `thread_id`, `text`, and `audio` empty. The response has the new `thread_id`, `stage=interview`, and the name and age question ("First, what is your name, and how old are you?"; skipped when the account has a name and age is known), then the studies question ("which class or course are you in, and in which district and state?") with progress `0/5`: it is asked once, before the five questions, and not counted.
3. Keep that `thread_id`. Answer the studies question ("I am in B.Com second year in Satara, Maharashtra"); progress becomes `1/5` with the first profile question. Then send a new `message_id`, `lang=en`, `action=answer`, and `text`: "I help my father on the farm, repair phones, and enjoy electronics." One answer can fill several profile fields.
4. Continue answering with a fresh `message_id` each time. The graph asks about the first missing field. It moves to `stage=readback` when the topics are covered or five questions have been asked.
5. To correct the read-back, send `action=change` and the correction in `text`. To confirm it, send `action=agree` without an answer. A spoken/typed agreement can also be judged by the Decider; a missing/refused decision never confirms a profile.
6. Confirmation returns `stage=saved` and the Kaabil Card. `GET /profile/me` reads the persisted profile with `status=waiting_teacher`. The card is shareable straight away at `GET /cards/{share_code}` (no login) with `verified: false`; it shows `verified: true` once teacher verification (a later feature) checks it.
7. The student can change class or course and place with `PUT /profile/me/studies`, and the five fields with `PATCH /profile/me` (the card is rebuilt, keeps its share code, and waits for the teacher again) or remove everything with `DELETE /profile/me` (profile, card, threads, messages and saved graph state).

Typed Hindi (`lang=hi`) and Marathi (`lang=mr`) work with just OpenRouter. The service translates input to English and translates the approved reply/read-back back at the edges. English skips translation. With `SARVAM_API_KEY`, the existing Sarvam integration handles audio input, translation and speech output; each returned audio link expires after five minutes. Audio uploads are limited to 4 MB and WAV clips to 30 seconds. A speech-output failure returns text instead.

## Graph behavior

```mermaid
flowchart TD
    Start[Student message or button] --> Guide[Guide / Perplexity Decisions]
    Guide -->|distress above threshold| Alert[Stop and queue class teacher alert]
    Guide -->|active Profile / Profile button / confident route| Profile[Profile Agent / structured LLM]
    Guide -->|unclear| Choose[Ask which workflow]
    Guide -->|active Career / Career button / confident route| Career[Career Agent / rules + structured LLM]
    Guide -->|Eligibility| Later[Explain workflow is being built]
    Profile --> End[Return reply and checkpoint]
    Career --> End
    Alert --> End
    Choose --> End
    Later --> End
```

The graph runs once per message, with the same `thread_id` between turns. It uses ordinary nodes and conditional edges; there is no `interrupt()` conversation loop. Empty button/control turns need no Decider call. Message turns batch the relevant `noul`/`choice` questions into one Decisions request.

Routing priority is distress, an active workflow, an explicit button, a confident route, then clarification. The thresholds in `graph/decider.py` are starting values and need real student evaluation. Missing, refused or malformed answers remain `None`.

The Profile Agent receives only the current English message and relevant profile context. It has no database, arbitrary tool-execution or outbound-contact capability. Each extraction must cite a quote present in the current message; unsupported updates are discarded. This is a grounding check, not a proof that an LLM interpreted the quote correctly. Code applies updates, chooses the next missing topic, re-asks unclear answers once, and enforces five questions. An answer counts as unclear only when the Decider scores `clear_answer` at 0.5 or below **and** scores none of the five topics (`has_daily_life` ... `has_proud_moment`) above 0.5; in live tests short good answers scored about 0.5 on clarity but 0.9 on their topic. Code assembles read-back from accepted facts, and confirmation is required before writing the profile. Corrections preserve unmentioned fields. The studies answer goes through its own small model call (`StudiesOut`); code keeps only values backed by an exact quote and in range (school classes 9 to 12, years 1 to 6, short place names), never guesses, re-asks once if nothing usable came back, and reads them back first ("You are studying B.Com, year 2 in Satara, Maharashtra."). Confirmed, they are stored as facts (`course_level`, `class_level`, `course_name`, `year_of_study`, `district`, `state`); a redo without them keeps the earlier ones. Before it, a small call (`IntroOut`, `INTRO_SYSTEM`) reads name and age with the same quote check (name letters only, age 10 to 35); the read-back starts "Your name is Rahul. Your age is 20 years." (no gendered verb). An age that does not fit the class or course (for example 14 in B.Com) is asked once more instead of being kept. During the five questions, `ProfileTurnOut.conflict` flags an answer that contradicts the known age, class or course or place: code asks "Just to check: ... Which one is right?" (at most twice) and reads the answer with both small calls; `off_topic_reply` answers an off-topic question in one sentence and asks the question again (at most twice), without counting as a re-ask. On saving, the name goes on the account when it had none, and age becomes a confirmed `age` fact. The name is never sent to the interview or correction model. Interview tests about the five questions turn the studies and name questions off (`tests/conftest.py`); tests marked `studies` and `intro` run them.

## Persistence and retries

- `GRAPH_CHECKPOINTER=mongo` is the default. The MongoDB saver owns `graph_checkpoints` and `graph_checkpoint_writes`, alongside the 14 application collections. Checkpoints contain plain values and persist across app restarts.
- `GRAPH_CHECKPOINTER=memory` is available for temporary experiments and is refused in production.
- Conversation ownership is checked before checkpoint access. The caller cannot submit profile work, routing decisions, or a different student ID through the chat form.
- MongoDB leases allow one in-flight message per thread, including across workers. A concurrent request gets 409 and can retry.
- Retrying an identical message returns its cached response with `replayed=true`. A changed payload with the same `message_id` gets 409. A lost first response does not create a second conversation.
- Failed graph nodes resume from their saved step. If localization/delivery failed after the graph completed, retrying reuses that result. Finish the pending message before sending another answer.
- `CHAT_TIMEOUT_S` bounds the whole processing step. Profile writes and teacher alerts are idempotent, including after a crash between graph completion and response storage.
- Distress closes the thread and queues an alert when the student has a linked class. The reply asks for a trusted adult and does not claim a teacher was contacted when there is no class.

Phone/email/Aadhaar-like details and the known account name are redacted before model context and message storage. This small prototype filter does not implement the planned general Presidio or Granite Guardian integrations.

Provider requests have bounded retries. The Profile model falls back on transport/provider errors or invalid structured output; refusals, authentication failures, and insufficient-credit errors are not routed to another model. Provider error bodies and API keys are not returned or logged.

Structured calls disable optional reasoning for the default Nemotron model so short extractions and corrections leave enough output budget for validated JSON. Other models, including the Qwen fallback, receive only their existing supported parameters.

## Plan my path (Career Agent)

Started by `POST /chat/turn` with `button=career` (or a confident `career` route, or Career already active). Ported from Nikunj's prototype (`voice_models&profiler_agent/career/`): **rules decide what a student can reach, the LLM explains, code guards**.

```mermaid
flowchart TD
    S[Plan my path] --> P{Saved profile?}
    P -->|no| K[Build your profile first: Know me button]
    P -->|yes| M{Missing facts?}
    M -->|yes| Q[One question: class or course if unknown, Class 11-12 stream, age, how far they can go]
    Q --> R[Read-back: Yes or Change]
    R -->|agreed| G
    M -->|no| V[Vector search: paths closest in meaning to the profile, active, reachable levels]
    V --> G[Rules: every route is now / after current class / with a step / blocked]
    G --> L[Shortlist: vector score + small rule nudges, named goal, non-STEM and STEM kept]
    L --> X[LLM chooses 5-7 paths, one short call]
    X --> N[Code adds the named goal and 2+ non-STEM paths, max 8]
    N --> E[One call per card, all at once: why, with the student's words]
    E --> D[Guard: money stripped, rule route kept, made-up quotes dropped]
    D --> C[stage career_results + career cards]
```

- **Inputs.** The service loads the saved profile, its confirmed facts and the paths the student rejected into `known` before the graph runs; the agent code has no database calls. The catalogue (`careers` collection, seeded by `python -m scripts.seed_careers` from `scripts/data/careers.json`: 59 paths, 13 STEM and 46 non-STEM; 25 graduate paths added on 2026-11-20 with what was and was not checked written in each path's `sources`) is not loaded at start: the graph gets a `CareerSearch` (`shared/career_search.py`; `services/career_search.py` backs it with the repository) and reads current data on every suggestion, so a re-seed shows at once, without a restart. An empty catalogue (or one seeded before vector search, which has no `active` field: seed again) gets the polite "not loaded" reply.
- **How candidates are found (vector search, since 2026-11-27).** The seed embeds each path (BGE-M3, 1024 numbers) from its title, sector, summary, tags, `skills_now` and `learn`, and stores `embedding`, `embedding_model`, `embedding_hash`, `active` and `levels` (the entry levels of its routes). Know me embeds the profile (interests, skills, goals, daily life) when it is saved or edited; if that fails the profile still saves, and Plan my path embeds on demand when the vector is missing or stale (that one write of the vector happens during the turn, only while the profile is unchanged). The agent asks for the 30 closest paths with `$vectorSearch` on `careers_embedding`, with hard filters in the query: `active: true` and `levels` in the levels the student can reach (`career_rules.reachable_levels`: `check` itself on a plain route at each level, so only a stream already chosen closes a level). Rejected paths are excluded. So "I like fixing phones" finds mobile repair even with no shared word. Without a vector (no profile text, embeddings off or down) the same filters give paths in catalogue order, logged as a warning.
- **Facts.** Know me gives class or course, place and age. Plan my path asks, in one question, only what is still missing: class or course (if Know me has none), the Class 11-12 stream (`school_stream`), `age` and how far the student can go to study (`can_relocate`: home / district / state / anywhere). Values must be backed by an exact quote; unclear answers are re-asked once and then skipped (the rules then warn instead of ruling routes out). After the read-back is agreed (button, or a Decider `agrees` above 0.5; a failed Decider never confirms), the service saves them as confirmed facts. Income, caste and gender are never asked; the "costly" warning uses income only if Find money has already confirmed it.
- **Shortlist.** Score = vector score (Atlas cosine score, 0 to 1) + 0.005 x the rule points the shortlist always had: +4 for a path the student named, +1 for a route open now, for a degree student +2 for routes that need a degree and -1 for routes for Class 10 or below, +1 for a near route when the student stays local, -0.5 per watch-out. The points reorder paths about as close in meaning (a B.Com student sees bank PO or SSC CGL before Class 10 entry jobs) but cannot lift an unrelated path over a clearly closer one. The old count of the student's words found in a path's tags is gone. Top 14, plus any named path, plus enough non-STEM (4) and STEM (3) paths: from the first search, else a second search filtered on `entry.stem`.
- **Rules** (`integrations/agents/career_rules.py`, no LLM): the situation comes from facts; each route is `now`, `after_current`, `with_step` ("choose Science with Biology in Class 11") or `blocked` (stream already chosen, or past the age limit by the time the student can apply). Watch-outs: city routes vs how far the student can go, age limits, marks, cost with a confirmed low income.
- **LLM, in two steps** (`role="career"`, `OPENROUTER_CAREER_MODEL`; `OPENROUTER_CAREER_MAX_TOKENS` caps each call). First one short call (`CareerChooseOut`) picks and orders 5-7 paths and routes from the shortlist only, with a spoken summary. Then code adds the student's named goal and non-STEM paths, and one call per card (`CareerExplainOut`, up to 8 at the same time) writes why (with the student's words), a watch-out, three next steps and a headline, in English (translated at the edge). A model writes at a fixed speed, so one call writing every card took about 40 s; measured live, the split plan step takes about 21 s (choose about 7 s, the slowest card about 8 s, then translation and speech). Cards added by code are now explained too. If a card's call fails, the card still shows its checked facts without the why. Quotes not found in the profile are dropped, unknown ids are ignored, and a route the rules block is replaced by the rules' route.
- **Cards** (`CareerCard`): every fact (route, steps, cost range, earn-after, pay marked `official` or `estimate`) comes from the catalogue. Titles use the catalogue's Hindi/Marathi titles; the LLM's why and next steps stay English for now.
- **Feedback.** A message after the results ("coding is not for me") is checked with `CareerRejectOut` (exact quote, shown ids only); rejected paths are dropped and the plan is made again. `POST /careers/me/feedback` (`not_fit` / `interested`) is saved; `not_fit` paths are left out of every later plan.
- **Endpoints.** `GET /careers/me` (latest plan, ruled-out paths and why), `GET /careers/{career_id}` (the full path with this student's status per route, what you study, what you can become, pay, sources, state recruitment link), `POST /careers/me/feedback`, `POST /profile/me/facts` (confirm `school_stream`, `age`, `can_relocate`). Deleting the profile deletes the plan and the feedback.

## Find money (Eligibility Agent)

Started by `POST /chat/turn` with `button=eligibility` (or a confident `eligibility` route, or Find money already active). Design from `docs/KAABIL.md`: **the AI judges each criterion from the official clause, the rules engine checks hard limits and can veto.**

```mermaid
flowchart TD
    S[Find money] --> P{Saved profile?}
    P -->|no| K[Build your profile first: Know me button]
    P -->|yes| C{Private facts would help and no consent yet?}
    C -->|yes| CQ[Consent question: income, girl or boy; Yes / No]
    CQ --> M
    C -->|no| M{Facts still missing for schemes not yet ruled out?}
    M -->|yes| Q[One short question per turn, with tap choices: regular or distance, college type, percentile, other scholarship, income, gender]
    Q -->|answered or skipped| M
    M -->|no, answers heard| R[Read-back, income as ₹3,00,000: Yes or Change]
    R -->|agreed| J
    M -->|no| J[Per scheme, all at once: rules first; if no rule says no, one AI call judging every criterion with a quote from its clause]
    J --> F[Combine: rule no vetoes, missing fact is not sure, rule yes vs AI no goes to the teacher]
    F --> T[stage eligibility_results + scheme cards, code-written summary]
```

- **Catalogue.** `schemes` collection, seeded by `python -m scripts.seed_schemes` from `scripts/data/schemes.json` (types in `shared/schemes.py`). Each scheme keeps its official clauses word for word; each criterion cites one clause and may carry a hard rule on a confirmed fact. Loading refuses a criterion citing an unknown clause and any non-official link. The seed also embeds each scheme for the `schemes_embedding` index (not used by Find money yet). Seed before starting the API: Find money still loads the scheme list once at start.
- **Consent.** Income and gender are private (`SENSITIVE_FACTS`): asked only after the student says yes (saved as `users.sensitive_consent_at`, also settable with `POST /me/consent`). Anything but a clear yes is a no; then nothing private is asked or kept, and those criteria stay "not sure".
- **Questions.** One short question per turn, and only for facts that can still change a result: after each answer the open schemes are worked out again, and a scheme a known fact already rules out is not asked about. Each reply carries `choices` (`[{id, label}]`, labels in the student's language from a fixed table) and always a `skip`; the app sends the tapped `id` back as the form's `choice`, read by code with no model call. A typed plain number for the percentile or income is also read by code. Other typed or spoken answers go to the model (`MoneyFactsOut`); one answer may give several facts, and those are not asked again. An answer that misses the asked fact is re-asked once. "Change" at the read-back starts the questions again.
- **Facts.** Typed values must be backed by an exact quote and in range; "three lakh" becomes 300000 and is read back as ₹3,00,000. A percentage is not taken as a percentile. Agreed facts are saved as confirmed facts on the profile.
- **Judging** (`SchemeJudgementOut`, one call per scheme, up to 6 at once): only for schemes no rule has ruled out. A verdict counts only if it quotes the clause its criterion cites; a reason with a rupee amount is dropped. A failed call leaves the hard rules deciding and the rest "not sure".
- **Rules** (`integrations/agents/eligibility_rules.py`, no LLM): rule "not met" vetoes; rule "met" with AI "not met" becomes "not sure" and a teacher check (an `eligibility_check` alert to a linked class); an unknown fact is "not sure", never "no". Status is only eligible / not eligible / not sure.
- **Results.** Amounts, benefit, deadline (passed or not, with the next round), documents and the official apply link come from the catalogue. The summary is written by code; scheme names are locked so translation never changes them.
- **Endpoints.** `GET /eligibility/me` (latest results), `GET /schemes` and `GET /schemes/{scheme_id}` (public). Deleting the profile deletes the results.

## Files and tests

- `kaabil/integrations/openrouter.py`: Decisions and strict structured-completion HTTP clients.
- `kaabil/integrations/graph/runtime.py`: compiled Guide/Profile graph.
- `kaabil/integrations/agents/profile_runtime.py`: profile interview, evidence checks and correction logic.
- `kaabil/integrations/agents/career_runtime.py`, `career_rules.py`, `career.py`: Plan my path (questions, rules, shortlist, guard) and its model contracts.
- `kaabil/shared/careers.py`, `kaabil/models/catalog.py`, `kaabil/repositories/career_repository.py`, `scripts/seed_careers.py`: the career catalogue, plans and feedback.
- `kaabil/shared/career_search.py` (the `CareerSearch` seam), `kaabil/services/career_search.py`, `kaabil/services/profile_vectors.py`, `kaabil/services/catalogue_service.py`: vector search, profile vectors and seeding with vectors.
- `kaabil/services/career_service.py`, `kaabil/controllers/careers.py`: the `/careers` endpoints.
- `kaabil/services/chat_service.py`: authenticated turn orchestration, localization and result commits.
- `kaabil/repositories/`: checkpoints, leases, cached messages, profile writes and teacher alerts.
- `kaabil/controllers/chat.py`: flat form parsing and signed audio playback.
- `.env.example`: keys, models, timeout and checkpoint settings.

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -q
uv run python -m scripts.export_openapi --check
```

Tests use explicit fake model outputs and HTTP mock transports. Integration tests exercise the real graph, HTTP auth, MongoDB checkpoint restart, duplicate requests, leases, confirmation, redaction, localization and signed audio. They do not spend API credits or establish real-model extraction/routing accuracy. Run a live smoke test after adding your key.

Career tests: `tests/test_career_rules.py` (entry rules on the real catalogue, rule points on top of vector scores, reachable levels), `tests/test_career_graph.py` (the flow, guards and re-ranking with scripted answers and an in-memory `RankedSearch`), `tests/test_career_search.py` (MongoDB vector search: a synonym match with no shared word, the hard filters, re-seeding embeds only changed text, a failed seed writes nothing), `tests/test_profile_vectors.py` (profile vectors on save and edit, on demand after a failure) and `tests/test_career_api.py` (HTTP, MongoDB vector search, facts, plans, feedback, deletion, a re-seed showing without a restart). Vector tests wait for the search index to be queryable and for writes to reach it (`tests/search_wait.py`), and skip on plain `mongo:8`.

Find money tests: `tests/test_eligibility_rules.py` (rules and catalogue, including the KAABIL.md demo veto), `tests/test_eligibility_graph.py` (consent, one question per turn, tap choices, read-back, judging, quote checks, teacher check, outage) and `tests/test_eligibility_api.py` (HTTP, MongoDB, consent and facts saved, deletion).

### Changes to the Career Agent for vector search (2026-11-27)

1. `CareerAgent(api, search, max_tokens)` takes a `CareerSearch` instead of the catalogue list; `build_graph(api, saver, careers=...)` likewise. Nothing is loaded at start; `_suggest` reads `search.all_active()` each time (empty, or no search: `NO_CATALOGUE` as before).
2. `_shortlist` is async and gets candidates from `search.search(...)` (30 closest, filtered on `active` and reachable levels, rejected paths excluded) instead of scanning the whole catalogue.
3. Removed: the count of profile words found in tags (`signals & tag_words`). Score is now vector score + 0.005 x the earlier points (0.02 at first; lowered 2026-11-28 because live scores sit between about 0.73 and 0.81) (named +4, now +1, degree +2 / Class 10 entry -1, local +1, -0.5 per watch-out), in `_points`.
4. A path the student named (the old broad match on title and tag words, now `_name_words`) is always added to the shortlist, also when vector search did not return it (before, its +4 did that).
5. The degree weighting only reorders the 30 paths vector search returns; a graduate path far from the profile in meaning is no longer pulled in by +2 alone.
6. STEM / non-STEM top-up: first from the rest of the candidates (as before), then from a second search filtered on `entry.stem` when still short.
7. New `career_rules.reachable_levels(situation)` (uses `check` on a plain route at each level); no change to `check`, `evaluate` or `situation`.
8. Unchanged: questions, read-back, facts, the choose call, explain calls per card, money stripping, rule routes, named-goal cards (`you_named_it`), 2+ non-STEM (`balance`), max 8 cards, ruled-out list, rejection flow.

Proof Checker, Connector, Teacher Helper and Data Updater remain draft contracts. Their future integrations can reuse the OpenRouter client and graph state.
