# Guide (router)

## Purpose
Every student chat message goes through the Guide first. It decides which workflow handles the message: Know me (Profile Agent), Plan my path (Career Agent) or Find money (Eligibility Agent). It also catches distress and stops everything when it finds it. It never talks to the student about content; at most it asks the student which workflow they want.

## Status
Planned for phase 1. Only the contracts exist so far: `graph/decider.py` (questions, thresholds, `Decision`) and `graph/state.py` (`GuideState`).

## Inputs from state
- `message` (English, may be empty), `button` (a workflow the student tapped), `action`
- `active_agent`, `stage`
- `profile.last_question`, which is sent to the Decider with the answer

## Outputs
`decision`, `active_agent`, `stage`, and for the end nodes also `reply` and `alert_teacher`.

## Graph nodes
```
guide (one Decider call) --route() in code-->
   alert_teacher   distress > 0.7: calm reply, alert_teacher=True, stage=alert
   <active agent>  an agent is already working (e.g. profile interview in progress)
   <button agent>  the student tapped Know me / Plan my path / Find money
   <route agent>   Decider route > 0.6 and not "other"
   ask_choice      otherwise: "What would you like to do?" + 3 buttons, stage=choose
```
The order above is fixed (`Decision` docstring in `graph/decider.py`).

## LLM vs code
| LLM (Decider) | Code |
|---|---|
| judges `distress`, `route`, and for the active agent `clear_answer` / `agrees`, as probabilities | thresholds, routing order, the stay-with-active-agent rule, what a failure means |

**Decider failure.** If the Decider fails, refuses or leaves out a key, the answer is "not answered" (`None`), never "no". Routing still works: the active agent continues, or the student is asked to choose.

**The `has_<field>` questions are dropped from the Decider.** The Profile Agent now collects 19 fields (see [profile.md](profile.md)), so its own extraction reports which fields an answer covered.

## Guardrails
- Distress is checked on **every** message, even mid-interview.
- IDs (Aadhaar, phone, bank) are masked before anything is passed on (KAABIL.md); planned with Presidio.
- The Guide never answers content questions itself.

## Data sources
None.

## Model role setting
`KAABIL_LLM_GUIDE`.
- PROFILE_FLOW names `pplx-decider-flash` through OpenRouter's Decisions API, but that id is not in OpenRouter's chat model list (checked 2026-11-19). It needs checking in phase 1.
- Fallback: a small, fast chat model with a structured `Decision` output.

## Tests and how to check quality
- **Unit, fake model:** each of the 5 routing rules; the Decider failing; the student switching workflow mid-interview; a button overriding the route.
- **Quality, real model:** a labelled set of messages (distress / profile / career / eligibility / other, in simple English as translated) scored for routing accuracy and false distress alarms. The distress threshold is tuned on it.

## Open questions
- The real Decider endpoint and its cost per call.
- Should a strong career question mid-interview switch workflows, or wait until the profile is saved?

## Change log
| Date | Change |
|---|---|
| 2026-11-19 | First version (spec; phase 0). |
