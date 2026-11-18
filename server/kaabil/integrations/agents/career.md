# Career Agent (Plan my path)

## Purpose
The Career Agent shows a student the career paths that fit their situation. It covers non-STEM paths as well as STEM. For each path it gives:
- why the path fits, in the student's own words
- the route from where they are now, and what they will study
- what they can become
- time, cost and when earning starts, all from the checked catalogue
- three next steps for the coming months

## Status
- **Prototype works:** `voice_models&profiler_agent/career/` and the Career recommendations tab.
- **Quality check:** `bench/run_career.py`.
- **LangGraph port:** phase 3.

## Inputs from state
- `profile` fields and confirmed facts: class, stream, age, marks, district, constraints, income, interests, aspiration
- `career.excluded` and `career.feedback` from earlier "this doesn't fit" taps
- `lang`

## Outputs
- `career.cards`: path id, route id, fit, why points with quotes, watch-out, first steps, headline and summary in the student's language
- `career.situation`, `reply` (spoken summary), `stage=career_results`

## Graph nodes (phase 3)
```
load_profile (code) -> situation (code: rules.situation) -> check every route (code: rules.check)
  -> shortlist (code: score eligible paths on the student's words; keep non-STEM and STEM in the mix)
  -> explain (LLM, structured: pick and order, why + quotes, watch_out, first_steps, summary)
  -> guard (code) -> stage=career_results
feedback: "doesn't fit" (+ reason) -> run again with exclude; "interested" -> saved
```

**Rules** (`rules.py`), with no LLM:
- **Situation.** The profile is turned into a situation: completed level, current class or course, stream, years to the next level, age, marks, travel limit, low income.
- **Route status.** Each route gets one status:
  - *now*
  - *after_current*: after finishing the current class
  - *with_step*: e.g. "choose Science with Biology in Class 11"
  - *blocked*: wrong stream, or past the age limit by the time they can apply. Blocked routes are never shown.
- **Watch-outs.** These are added for: a city route when the student can't travel, a costly route on a low income, marks below the minimum.

**Guard**, in code after the LLM:
- removes money and percentages from LLM text
- keeps the rules' route if the LLM picked a blocked one
- makes sure a path the student named is present, and at least 2 non-STEM paths
- caps the list at 8 cards

## LLM vs code
| LLM | Code |
|---|---|
| picks and orders from the shortlist, explains why with the student's quotes, writes watch-outs, next steps and the spoken summary | eligibility, routes, wait times, age and stream blocks, watch-outs, all numbers, the guard |

## Guardrails (KAABIL.md and prototype)
- Careers come only from the checked catalogue.
- Cost and pay are shown as ranges with source and date, marked *official* or *estimate*.
- It never promises a job or salary.
- At least one low-cost option and one near-home option.
- No fixed cap on the number of options in the team plan; the prototype caps at 8 for readability.
- Big choices (dropping out, high fees, moving city) go to a teacher or parent first.
- Only institutes on official lists (UGC, AICTE, NCVT).

## Data sources
- **Catalogue:** `career/careers.json`, with 34 paths (13 STEM, 21 non-STEM) in 14 sectors. Each path has:
  - routes by entry level, where you study, duration, cost and steps
  - what you learn, the ladder of roles and pay
  - sources with how each was checked
  - It moves into MongoDB's `careers` collection in phase 3.
- **Official syllabi:** `career/ingest.py` (see [data_updater.md](data_updater.md)).

## Model role setting
`KAABIL_LLM_CAREER`. The explanation is long, so allow about 4,500 output tokens; less cuts the JSON off.

## Tests and how to check quality
- **Unit:** `rules.situation` / `rules.check` on edge cases ("B.A. 2nd year", Class 9 with no stream, ITI, age limit at the time of applying).
- **Quality (`run_career.py`) on the 6 personas:**
  - 0 money in LLM text
  - every route passes the rules
  - ≥2 non-STEM paths and ≥2 sectors
  - quotes found in the profile
  - seconds per suggestion

Prototype result: 0 money, all rules ok, 91 of 97 quotes found, 15–22 s per student on the free model.

## Open questions
- Should the team's `FitScores` (interest, skill, reach, demand) be shown or only used for ordering?
- Where do demand data come from (PLFS, Skill India)?

## Change log
| Date | Change |
|---|---|
| 2026-11-19 | First version (spec from the prototype; phase 0). |
