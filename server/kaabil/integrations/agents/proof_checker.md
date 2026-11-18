# Proof Checker (Village Missions)

## Purpose
Students do real village tasks ("missions") and send a photo as proof. The Proof Checker advises whether the photo shows the task done. Code checks GPS, time and photo reuse. The teacher signs before the Proof of Skill credential and the ₹70 are released.

## Status
Not built; contract only (`PhotoCheckOut` in `agents/others.py`). It is not part of the chat graph: the app calls it when a mission is submitted.

## Inputs
The mission (task description, place, time window), the photo, its GPS and timestamp, and perceptual hashes of earlier photos.

## Outputs
- `PhotoCheckOut`: `shows_task` (verdict), `what_it_shows`, `faces_present`
- code flags: GPS outside the area, time outside the window, reused photo
- a review card for the teacher

## Flow (planned)
```
code checks (GPS inside mission area, time inside window, perceptual hash vs earlier photos)
  -> vision LLM (structured PhotoCheckOut) -> blur faces if present
  -> teacher review card (advice + flags) -> teacher signs -> credential + payment released
```

## LLM vs code
| LLM (vision) | Code |
|---|---|
| does the photo show the task; describes it; faces present? | GPS, time, reuse (`imagehash`), face blurring, release only after the teacher signs |

## Guardrails (KAABIL.md)
- The teacher signs before any credential or money is released. The agent only advises.
- Faces are blurred.
- A reused photo is flagged.
- Detecting photos copied from the internet is out of scope.

## Model role setting
`KAABIL_LLM_PROOF_CHECKER` must be a **vision** model on OpenRouter. KAABIL.md names Qwen2.5-VL; `nvidia/nemotron-3.5-super-vl` also takes images. `llm.py` sends images as OpenAI-style `image_url` content parts.

## Tests and how to check quality
A small labelled photo set (task done, not done, unrelated, reused), scored on accuracy, false "done" calls and face detection.

## Open questions
Where faces are blurred (on the phone before upload is better for privacy); the mission catalogue format.

## Change log
| Date | Change |
|---|---|
| 2026-11-19 | First version (spec; phase 0). |
