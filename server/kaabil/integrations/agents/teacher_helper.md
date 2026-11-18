# Teacher Helper (Teacher view)

## Purpose
The Teacher Helper helps one teacher run a class:
- a class summary (who finished a profile, who is stuck, who needs a scholarship check)
- talent alerts (a student with a strong, verified strength worth encouraging)
- drafts of teaching modules the teacher can edit and sell

It only suggests; the teacher decides.

## Status
Not built; contracts only (`ClassSummaryOut`, `TalentAlertOut`, `ModuleDraftOut` in `agents/others.py`). It is called by the teacher's screens and can also run as a scheduled summary.

## Inputs
The teacher's own class only: profiles, profile verification status, mission results, career interests, eligibility results.

## Outputs
`ClassSummaryOut` (summary + talent alerts, student ids from this class only), `ModuleDraftOut` (title, summary, lesson titles).

## Flow (planned)
```
load class data (code: this teacher's class only, personal details hidden)
  -> summarise (LLM, structured ClassSummaryOut)
  -> code: drop any student_id not in the class
module draft: teacher topic -> LLM ModuleDraftOut -> teacher edits -> publish
```

## LLM vs code
| LLM | Code |
|---|---|
| writes the summary, picks talent alerts with a reason, drafts modules | class boundary, id check, what data is sent (no contact or ID numbers), publishing |

## Guardrails (KAABIL.md)
- It only suggests; the teacher decides.
- Student data stays within that teacher's class.
- No labels such as "weak student". Strengths only, the same rule as the Profile Agent.

## Model role setting
`KAABIL_LLM_TEACHER_HELPER`.

## Tests and how to check quality
- **Unit:** a cross-class id is dropped.
- **Quality:** a teacher rates summaries on a sample class; no labels or invented facts.

## Open questions
How often summaries run; module pricing is outside the agent.

## Change log
| Date | Change |
|---|---|
| 2026-11-19 | First version (spec; phase 0). |
