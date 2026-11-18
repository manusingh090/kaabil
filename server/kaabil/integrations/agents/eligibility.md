# Eligibility Agent (Find money)

## Purpose
For each scholarship or scheme, the Eligibility Agent tells the student, criterion by criterion, whether they meet it: met, not met or not sure. Each judgement cites the official clause. It also lists the documents the student still needs. It is **AI-led with a rule veto**:
- The AI reads the official text and judges every criterion.
- A rules engine checks the hard limits and can overrule it.
- When the two disagree on something unclear, a teacher checks.

## Status
Not built; contracts only (`agents/eligibility.py`, `EligibilityWork` in `graph/state.py`). Planned after the Career Agent (phase 5). The mentor's eligibility prompt is to be folded in when it arrives.

## Inputs from state
- **Facts:** age, class or course, course level, study mode, institution type, marks or percentile, income, other scholarship held, gender, category, disability, state.
  - Most are already collected and confirmed by the Profile Agent's read-back.
  - Missing ones are asked here and kept in `eligibility.pending_facts` until confirmed.
- **Scheme data from MongoDB:** clauses (`scheme_clauses`), hard rules (`scheme_rules`), documents.

## Outputs
- `eligibility.results` (`SchemeResult` per scheme), `reply`, `stage=eligibility_results`
- a teacher check when the AI and the rules disagree

## Graph nodes (planned)
```
facts_needed (code: which facts the candidate schemes need that are missing or unconfirmed)
  -> ask_fact (LLM writes the question) / read_facts (LLM: FactReadOut, "teen lakh" -> 300000)
  -> readback_facts (confirm numbers in the student's language) -> facts confirmed
  -> candidates (code: schemes for this state/level; vector search on scheme text)
  -> judge (LLM per scheme: SchemeJudgementOut, every criterion with clause_id + quote)
  -> veto (code: rules engine on confirmed facts; quote must exist in the clause)
  -> verdict (code: eligible / not eligible / not sure; disagreement on unclear -> teacher check)
```

## LLM vs code
| LLM | Code |
|---|---|
| reads facts from speech (`FactReadOut`), judges each criterion against the clause with a quote, lists missing documents (ids from the scheme's list only) | which facts are needed, read-back, hard limits (income, class or course, marks, school or course type, dates), the quote check, the final verdict |

## Guardrails (KAABIL.md)
- Every criterion cites its clause.
- Amounts and dates come from the database, never from the LLM.
- When the AI and the rules disagree, a teacher checks.
- It only ever says eligible, not eligible or not sure; never "you will get it".
- Links go only to official `.gov.in` sites or the National Scholarship Portal. It never asks for a fee.
- When a deadline has passed, it says so and shows when the next round opens.

## Demo cases
- **Rahul, Central Sector Scholarship:**
  - B.Com year 2 by distance learning, 85th percentile, income ₹3 lakh.
  - The AI judges marks and income "met".
  - The rule "regular course only" vetoes, so the result is not eligible, with the clause.
  - Then the schemes he does qualify for are shown.
- **Priya, NMMSS:** a private school, so the school-type rule vetoes the AI's "likely".

## Data sources
- **Schemes:** `schemes`, `scheme_clauses` and `scheme_rules` in MongoDB, kept current by the [Data Updater](data_updater.md) with human approval.
- **Facts:** the Profile Agent's confirmed facts.

## Model role setting
`KAABIL_LLM_ELIGIBILITY`. It needs a model that quotes accurately. Check it with the quote-exists test before switching.

## Tests and how to check quality
- **Unit:** the rules engine on the demo cases; the veto beats "likely"; a quote that doesn't exist makes the judgement "not sure".
- **Quality:** a labelled set of student and scheme pairs, scored on accuracy per criterion, quote validity, and wrong "eligible" calls (the worst error).

## Open questions
- Number of schemes in the pilot state and how they are chunked for vector search.
- The mentor's prompt.

## Change log
| Date | Change |
|---|---|
| 2026-11-19 | First version (spec; phase 0). |
