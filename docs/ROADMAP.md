# Roadmap: features and USPs still to build

What is built today, what is missing, and the order we build the rest in. Written for the industry-expert review (2026-11-25). Project facts stay in [KAABIL.md](KAABIL.md); this file only tracks the work.

A proposed design for the next features (fill any form, local jobs on WhatsApp, map, mentors, push, parent WhatsApp, cost and payback, vector search) is in [PLAN_NEXT.md](PLAN_NEXT.md), for the team to comment on.

## Where we stand

| Area | Status | Notes |
|---|---|---|
| Login (phone + code), roles | Built | Fixed code `1234` for the prototype; real OTP SMS is planned |
| Know me (voice profile, Kaabil Card) | Built | Hindi, Marathi, English; read-back before saving; edit and delete |
| Plan my path (Career Agent) | Built | 59 paths; rules decide routes, AI explains; ranges with sources |
| Find money (Eligibility Agent) | Built | 4 schemes from official text; AI judges with clause quotes; rules veto |
| Mentor view | Built (2026-11-28) | Replaced the teacher view: groups and chats, missions to sign, alerts about mentees, jobs to refer to (openings and WhatsApp jobs), modules to sell (simulated payment). Profiles are not checked |
| Voice (Sarvam) and LangSmith tracing | Built | Speech, translation with locked scheme names, text to speech |
| Offline queue | Partly | Server ignores replayed message ids; the new app has no outbox yet |
| Safety guardrails | Partly | Each agent has its own guardrails, and distress alerts the student's mentors; general Presidio and Granite Guardian checks are not wired in |
| **Village Missions + Proof Checker** | **Built** (2026-11-25) | 8 missions; photo checks; the mentor signs; ledger; Proof of Skill on the card. Payouts simulated; place check against mission sites (2026-11-28); face blurring paused for the demo |
| In-app alerts | Built (2026-11-28) | Deadlines at 7, 3, 1, 0 days; new missions nearby; mentor messages; bell on Home; no push |
| Door Openers (Connector) | Partly built | WhatsApp employer vacancies, owner confirmation, student feed and interest in Village Missions. Mentor and apprenticeship matching are pending. |
| Partner / CSR view | Not built | Old portal in `partner_web/` follows the earlier plan |
| Data Updater | Not built | Contract only (`ProposedChangeOut`) |
| Hosted demo, Android build | Not built | Runs on a laptop in Chrome today |

## USPs, and what makes each one true

| USP we claim | Proof today | What's missing |
|---|---|---|
| Voice first, in the student's language | Know me by voice in 3 languages | More languages are a config change (see P2) |
| Eligibility the student can trust | Clause quotes plus a rules veto (the Rahul case) | More schemes; the Data Updater keeping rules current |
| Mentor in the loop | Signs missions (paid per mission), alerts, referrals, modules | Real payments for modules; mentor approval in a pilot |
| **Proof of skill, paid** | Village Missions: mentor-signed Proof of Skill on the card, ₹70 recorded | Real payout rail; face blurring (paused for the demo) |
| Every rupee traced for CSR funders | Ledger: one entry per share of every approved mission | **Impact view** to show it (P0) |
| Works on patchy internet | Server side only | **App outbox** (P0) |

## Plan

Sizes: S is about a day, M a few days, L about a week, for one person.

### P0: before the expert demo

These turn the pitch into something on screen. Without Village Missions, our main USP is only a slide.

1. **Village Missions + Proof Checker (L). Done 2026-11-25**, except face blurring (paused for the demo) and real payouts. Place check, indexed reuse with whose photo it was, and a one-line summary added 2026-11-28. The Proof Checker also reads the photo's metadata and flags signs of AI-made photos (advice for the teacher). Next step there: a dedicated AI-image detector model or service, and checking C2PA Content Credentials with the official verifier.
   - A mission catalogue (seed about 8 real village tasks, for example a soil test log, a ration-card help desk or a crop price survey).
   - The student picks a mission and sends a photo with GPS and time.
   - The Proof Checker checks the photo with Qwen2.5-VL against the task, flags reused photos by perceptual hash (`imagehash`) and blurs faces.
   - The student's mentor signs it off. The student gets a Proof of Skill line on the Kaabil Card, and a ledger records ₹70 to the student, ₹10 to the mentor and ₹20 to Kaabil. Payouts are simulated in the prototype.
   - Endpoints: missions list, accept, submit proof, mentor sign-off, student ledger.
2. **Offline outbox in the app (M).**
   - Messages are saved on the phone when there is no network, shown as "waiting to send", and re-sent with the same message id when the network returns.
   - The server already ignores repeats, so a message is never answered twice. This is demo step 5.
3. **Impact view for CSR funders and districts (M).**
   - The partner role sees funds in, missions verified, rupees paid with the trail to each mission (photo, mentor, date), and the three success measures from app logs: profiles finished within 3 minutes, students applying within 90 days, and scholarships credited.
   - Read-only. No student's private answers are shown.
4. **Safety layer (M).**
   - Presidio hides personal details before anything is stored or traced.
   - A prompt-injection screen runs on every agent input (Granite Guardian or a small classifier).
   - Already built: distress in a student's message alerts their mentors, through the Guide's distress check.
5. **Demo readiness (S).**
   - One command loads demo data (Priya, mentor Meena with her group, missions, modules).
   - Add a Dockerfile for the API and a hosted demo URL, so experts can try it without our laptop.

### P1: right after

6. **Application tracker (M).**
   - Each scheme moves through applied, under review and credited, with the student updating it, or their mentor for them.
   - The tracker feeds the 40% and 2× measures. Reminders go out before deadlines, and a passed deadline shows when the next round opens.
7. **Data Updater with approval (M).**
   - Weekly, it reads each scheme's official page (`source_url`), proposes changes with the quoted line, and a person approves them in an admin screen.
   - Old rules are kept, so a change can be undone.
   - Add NMMSS and SC Post-Matric once their official text is read.
8. **Door Openers / Connector (L).**
   - Verified local mentors, apprenticeships (NATS) and jobs, matched to the student's paths.
   - The student can report or block (demo build: numbers are shown between mentors and members).
9. **Real OTP and Android build (S).**
   - An SMS OTP provider replaces the fixed code.
   - A signed Android APK lets a student try it on a real phone.

### P2: pilot scale

10. **Help by stage (M).**
    - Class 9 to 10: which stream to choose. Class 11 to 12: which courses and institutes.
    - Today's paths assume a graduate.
11. **More languages (S each).**
    - Add Tamil, Telugu or Bengali through Sarvam.
    - Agents stay in English, so only the edges and the app's own text change.
12. **Mentor modules (M). Done 2026-11-28** with simulated payment (80% mentor, 20% Kaabil). Next: real UPI payments through a gateway, module ratings.
13. **Agent quality checks (M).**
    - Gold profiles and eligibility cases (`data/gold_profiles.json`, `data/maybe_cases.json` are starting points) are scored on every change, with results in LangSmith.

## Open decisions for the team

- Missions: which real tasks, and who (panchayat, NGO) posts them in the pilot?
- Payout rail for the ₹70: UPI through a partner NGO, or vouchers?
- Hosting: which cloud for the demo, and is MongoDB Atlas acceptable for student data?
- Which of P0 each member owns.
