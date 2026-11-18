# Data Updater (background, weekly)

## Purpose
Scheme rules, course syllabi, fees and dates change. Every week the Data Updater reads the official pages and documents, and proposes changes to the schemes, clauses, rules, careers and institutes data. A person approves each change before it goes live. Old versions are kept so a change can be undone.

## Status
- **Not built in the server;** contract only (`ProposedChangeOut` in `agents/others.py`).
- **Working pattern in the prototype:** `voice_models&profiler_agent/career/ingest.py`.
  - It downloads official curriculum PDFs (DGT/BharatSkills, NQR qualification files), extracts the syllabus with the LLM, and keeps only items whose quote is really in the PDF.
  - It stages them for review, and an approval step publishes them, marked `learn_source: official`.
  - Results: the ITI Electrician curriculum gave 10 modules and 8 job roles; the Data Entry Operator file gave 3 modules plus an entry rule.

## Inputs
A list of official sources per record (URL, kind, last hash), and the current record from MongoDB.

## Outputs
`ProposedChangeOut` per change (target collection and id, field, new value, source quote), saved as *pending* for a person to review.

## Flow (planned)
```
weekly job: for each source -> fetch -> hash unchanged? skip
  -> text (pypdf / HTML) -> extract (LLM, structured, every item with a quote)
  -> code: quote must be in the text, value differs from current, field allowed for that collection
  -> pending review (admin screen) -> approve -> new version live, old version kept
```

## LLM vs code
| LLM | Code |
|---|---|
| reads the official text, proposes field values with quotes | fetching, hashing, the quote check, the diff against current data, the allowed-field list, versioning, publishing only after approval |

## Guardrails (KAABIL.md and prototype)
- A person approves before anything goes live.
- Old rules are kept so a change can be undone.
- Only official sources (`.gov.in`, NSP, DGT, NCVT, UGC, AICTE).
- Without a verbatim quote, nothing is proposed.

## Model role setting
`KAABIL_LLM_DATA_UPDATER`. Official PDFs are long, so use a model with a large context window, and set `max_tokens` for the size of the extraction.

## Tests and how to check quality
- **Unit:** a made-up quote is rejected; an unchanged hash is skipped.
- **Quality:** the share of proposals the reviewer approves without edits, and missed changes on a known diff.

## Open questions
Scanned PDFs (need OCR); how the admin review screen fits the partner portal.

## Change log
| Date | Change |
|---|---|
| 2026-11-19 | First version (spec, with the prototype `ingest.py` as the pattern; phase 0). |
