# Connector (Door Openers)

## Purpose
The Connector suggests verified people and openings from the student's own area that fit the student's profile and chosen career paths: mentors, apprenticeships and jobs. Contact details are masked, and the teacher is copied on chats.

## Status
Not built; contract only (`MatchOut` in `agents/others.py`). It is called by the app (Door Openers screen), not by the chat graph.

## Inputs
- the student's verified profile and the Career Agent's chosen or "interested" paths
- verified mentors and opportunities from MongoDB, near the student's district

## Outputs
A list of `MatchOut`: `target_kind` (mentor / opportunity), `target_id`, `fit`, `reason`.

## Flow (planned)
```
candidates (code: verified only, same district or within travel limit, matching sector)
  -> vector search on profile vs mentor/opportunity text (BGE-M3 embeddings)
  -> rank + reason (LLM, structured MatchOut; target_id must be a given candidate)
  -> code: drop unknown ids, mask contact, copy teacher on first contact
```

## LLM vs code
| LLM | Code |
|---|---|
| fit and a one-line reason in the student's terms | verified-only filter, distance and travel limit, id check, masking, teacher copy, report and block |

## Guardrails (KAABIL.md)
- Verified people only.
- Phone numbers are masked.
- The teacher is copied on chats.
- The student can report or block.
- Openings that ask for a fee are never shown.

## Model role setting
`KAABIL_LLM_CONNECTOR`.

## Tests and how to check quality
- **Unit:** an unknown id is dropped; an unverified person is never returned; the distance filter works.
- **Quality:** a hand-labelled student-to-mentor fit set.

## Open questions
Who verifies mentors and how (teacher, NGO partner); the opportunity sources (apprenticeship portal, local employers).

## Change log
| Date | Change |
|---|---|
| 2026-11-19 | First version (spec; phase 0). |
