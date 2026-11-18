# Profile Agent (Know me)

## Purpose
The Profile Agent turns the student's own spoken words into a profile. It covers who they are, where they study and live, what they do every day, what they enjoy and want to become, and their money and travel limits. The profile then feeds the Kaabil Card, the Career Agent and the Eligibility Agent. A teacher verifies the profile before the card is shared.

## Status
- **Prototype works:** `voice_models&profiler_agent/proto/agent.py`, with `proto/schema.json` and the Conversation tab.
- **Benchmarks:** `bench/run_dialogues.py` replays 6 simulated students with twists (corrections, contradictions, vague income, refusal, off-topic, prompt injection).
- **LangGraph port:** phase 2.
- **Team decision 2026-11-19:** keep all **19 fields**. This replaces PROFILE_FLOW's 5 soft fields and 5-question limit, because the Career and Eligibility agents need class, stream, place and income.

## Fields (from `proto/schema.json`)
| Kind | Fields | Saved as |
|---|---|---|
| About the student | `name`, `age`, `gender`*, `category`*, `disability`* | facts (`Fact`) |
| Study | `class_or_year`, `stream_or_course`, `study_mode`, `institution`, `last_marks`, `favourite_subjects` | facts plus soft text |
| Place | `village`, `district`, `state` | facts |
| Strengths and wishes | `daily_life_skills`, `aspiration` | profile (soft), with the student's quotes |
| Limits | `constraints` (travel, time, family), `family_income`*, `documents` | facts plus soft text |

\* Sensitive: asked once, can be skipped, never pushed, never asked again after a skip.

Fields marked *lock* in the schema are read back and confirmed before saving.

## Inputs from state
- `message`, `action` (`start` / `answer` / `agree` / `change`)
- `decision.clear_answer`, `decision.agrees`
- `profile` (`ProfileWork`)

## Outputs
- `profile` (fields, evidence quotes, doubts, locked, asked, retried, last_question, readback, stage)
- `reply` (the next spoken question or the read-back)
- `stage` (`interview` / `readback` / `saved`)
- confirmed `Fact`s for the Eligibility Agent

## Graph nodes (phase 2)
```
extract (LLM, structured: updates with quotes + confidence, doubts, skipped)
  -> apply_rules (code)
       low confidence           -> doubt, not a fact
       contradicts a known value -> doubt, unless the student corrected themselves
                                    (SELF_CORRECTION words) or it only adds detail (_refines)
       locked field              -> changes only on an explicit correction at read-back
  -> doubt open?                 -> clarify (LLM writes one short question about it)
  -> required fields filled, or question budget used -> readback (LLM, student's language)
  -> else                        -> next_question (LLM, first missing field by priority, building on the last answer)
readback --agrees--> save (code: profile + Kaabil Card, waiting for teacher check) -> stage=saved, offer "Plan my path"
         --change--> correct (LLM) -> apply_rules -> readback
```

**Context.** Each LLM call gets the structured profile, a running summary and the last 6 turns, so context does not depend on how long the talk gets. In the prototype this kept re-asks of known facts at zero on the persona replays.

## LLM vs code
| LLM | Code |
|---|---|
| extracts values with quotes and confidence; writes the next question, a clarifying question, the read-back and corrections | confidence threshold (0.6), doubts and contradictions, locks, skip rules for sensitive fields, field priority, question budget, re-ask once, digits to words (`services/numwords.py`), saving |

## Guardrails
- Strengths and interests only; no labels like "weak student".
- Read-back before saving, in the student's language.
- Unclear speech is re-asked once, more simply, and then the agent moves on.
- Prompt injection in the answer ("ignore your rules…") is treated as content, never as an instruction. The persona replays score this.
- Distress is handled by the Guide, before this agent runs.
- The student can see, edit or delete their profile; the teacher verifies it.

## Data sources
`proto/schema.json`, which moves to the server in phase 2 as the contract in `shared/domain.py`.

## Model role setting
`KAABIL_LLM_PROFILE`.
- The prototype used `nvidia/nemotron-3.5-super-vl:free`.
- Phase 0 check (2026-11-19): `anthropic/claude-haiku-5.5` returned a valid `ProfileTurnOut` in 2.9 s for $0.0002.
- `qwen/qwen3.8-flash` sent `""` for an empty field, which the contract rejects (contract fix in phase 2).

## Tests and how to check quality
- **Unit, fake model:** doubts, contradiction vs refinement, locks, skip, budget, read-back agree and change.
- **Quality, real model:** the 6 personas, scored on fields right, re-asks of known facts (context loss), injections obeyed, seconds per turn and cost. The port must match the prototype's scores or do better.

## Open questions
- The question budget for 19 fields (tune on the personas).
- Which fields the teacher must verify vs the student confirms alone.

## Change log
| Date | Change |
|---|---|
| 2026-11-19 | First version (spec from the prototype; phase 0). |
