# Kaabil: project context

Team Cache Me · Army Institute of Technology, Pune · Citi India Hackathon
Team: Manjeet Singh (lead; Flutter, backend), Nikunj Santosh Tangle (AI agents, voice), Jagdeep Singh (backend, integrations), Diwansu Pilania (AI agents), Ritika Gautam (UI/UX). Mentor: Ravi Gupta.

This file holds everything the team has discussed and agreed so far, so that anyone (and any Claude Code session) can start with the full picture. Nothing here is a hard rule. API endpoints, repo layout, data schemas and security are **not decided yet**; we'll work those out while building.

---

## 1. The problem

**Problem statement:** *Reimagining Education & Economic Empowerment for Rural India.*

Rural students have talent but no path. They don't know what they're good at, which careers are realistic for them, or which scholarships and schemes they already qualify for. The help that exists is in English, text-heavy, and built for city students.

Facts we use (ASER 2023 "Beyond Basics": 34,745 rural youth, 28 districts, 26 states):
- 13.8% of rural boys aim for the army: aspirations are narrow because exposure is narrow.
- Only 5.6% take vocational courses.
- About 90% of rural homes have a smartphone: the channel exists.

**Who we serve:** rural students from Class 9 up to graduation, and their village teachers. Villages with no internet at all are out of scope (but we handle patchy internet; see offline queue).

**The three goals from the PS that Kaabil answers:**
1. **Discover:** help a student find their strengths.
2. **Learn:** show a realistic path to a career.
3. **Claim:** get them the opportunities and money they qualify for.

---

## 2. Our solution: Kaabil

**Pitch:** *Other apps tell a rural student what they could become. Kaabil lets them prove it on real village work, and get paid for it.* Proof, not advice.

What makes us different from teams building "a career chatbot":
- **Voice first, in the student's language:** Hindi, Marathi or English. A student talks about their daily life; they don't fill forms.
- **Proof of skill:** Village Missions turn real paid work from local shops and farms into a verified credential.
- **Eligibility the student can trust:** AI reads the official scheme text, a rules engine guards the hard limits, and every answer cites the clause.
- **The mentor is in the loop** (since 2026-11-28; it was the village teacher before): signs off missions, gets paid per mission, vouches for skills, refers students to jobs and sells short modules. Mentors are the trust layer. Profiles are no longer checked by anyone.
- **One app** with role views, not four apps.
- **Works on patchy internet** via an offline message queue.
- **Open-source models** for the agents; voice (speech, translation, text to speech) through Sarvam's API.

### Modules
| Module | What it does | Agent behind it |
|---|---|---|
| **Voice profile** | A 3–4 minute spoken story about daily life becomes a skills profile and a shareable **Kaabil Card**. Ready to share at once; mentors vouch for skills next to it. | Profile Agent |
| **Career options** | Every career that fits (no fixed number; we dropped the earlier "3 + 2" cap), each with time, cost, income and entry route. | Career Agent |
| **Eligibility check** | For each scholarship or scheme: every criterion marked met / not met / not sure, with the clause cited, and the missing documents listed. | Eligibility Agent |
| **Village Missions** | Paid work that local employers post by WhatsApp voice note. The student says they are interested, the employer accepts, the student sends a photo of the work, and the employer confirms it: a Proof of Skill credential. (Decided 2026-11-28; the earlier CSR-funded catalogue missions stay, signed by the student's mentor.) | Proof Checker |
| **Door Openers** | Verified people from the student's own area: mentors, apprenticeships, jobs. Mentors refer their mentees to openings and local jobs. | Connector |
| **Mentor view** | A mentor runs groups: chats, missions to sign, alerts about mentees, jobs to refer to, and modules to sell (replaced the teacher view on 2026-11-28). | Teacher Helper |

### The app
- **One Flutter app.** The login role decides the view: **student, mentor, partner** (employer). Teacher accounts no longer open the app (2026-11-28). (Partners = employers, CSR funders, district; mentors = Door Openers.)
- **Login:** simple phone OTP → token. No API gateway; keep it straightforward.
- **Language:** the student picks मराठी / हिंदी / English at the start.
- **Student home:** three big voice buttons: **Know me** (profile), **Plan my path** (careers), **Find money** (eligibility).
- **Offline queue:** when there's no network, the student's message is stored in a queue on the phone and sent when the network returns; the reply comes then. (We do *not* do audio sync through teachers' phones.)

### Idea discussed (not final, not in the deck)
Different help by stage: Class 9–10 → which stream to choose; Class 11–12 → which courses and institutes; graduation → jobs, apprenticeships, higher study and scholarships. For the demo we focus on **graduate students**.

---

## 3. How a message flows

```
Student speaks (Hindi / Marathi / English)
   → saved in the app's offline queue, sent when online
   → speech to text            (Sarvam saaras:v4)
   → translate to simple English (Sarvam sarvam-translate:v1; skipped for English speakers; scheme names locked)
   → Guide (router) picks one workflow
        Know me      → Profile Agent
        Plan my path → Career Agent
        Find money   → Eligibility Agent
     each with its own guardrails; shared tools: rules engine, MongoDB + vector search, LLM
   → translate back to the student's language (Sarvam sarvam-translate:v1)
   → text to speech            (Sarvam bulbul:v3)
   → answer in the student's language
```

**Agents only ever see simple English.** That way prompts, rules and guardrails are written once. Translation happens only at the edges. Before translating, the student confirms a read-back in their own language.

**Two running pieces (current plan):**
- **Main backend:** FastAPI: login, MongoDB, the agents, LLM calls, and voice. Voice (speech to text, translation, text to speech) runs inside the backend through Sarvam's API, so there is no separate voice service to run. The app talks only to the main backend.

---

## 4. The agents in detail

Eight agents. The Guide routes student messages to three workflows; four more agents are called directly by the app or on a schedule. **Guardrails belong to each agent**, not one shared filter. On top of that, every agent's input is screened for prompt tricks (Granite Guardian) and personal details are hidden before storage (Presidio).

### Guide (router)
- Reads the student's message (in English) and picks one workflow: Know me, Plan my path or Find money.
- Masks IDs before passing anything on.

### Profile Agent (Know me)
- **Does:** first asks the student's name and age (skipped when already known), then which class or course they are in and where (district, state); these are not among the 5 questions. Then asks about daily life (max 5 questions), pulls out interests, skills and goals, saves a profile and Kaabil Card. Class or course and place are saved as confirmed facts and shown on the card; the name goes on the account (the card shows the first name) and age is a confirmed fact, so Plan my path does not ask it again.
- **Guardrails:**
  - reads the profile back in the student's language before saving
  - if the speech is unclear, asks again
  - an age that does not fit the class or course is asked again, not saved
  - a later answer that contradicts an earlier one (age, class or course, place) is asked about ("which is right?"), never silently kept or replaced
  - an off-topic question gets one short answer, then the question again
  - asks only name, age, class or course and place as basic details; never sensitive details (income, caste, religion, gender, disability, documents), and the name is kept out of the interview model's input
  - records strengths and interests only, no labels like "weak student"
  - no one checks the profile before the card is shared (decided 2026-11-28); trust comes from mentor endorsements and mentor-signed Proofs of Skill
  - the student can see, edit or delete their profile
  - if the student sounds distressed, stops and alerts the student's mentors (in-app)

### Career Agent (Plan my path)
- **Does:** searches the career catalogue, scores fit on interest, skill, reach and demand, and shows every fit with time, cost, income and a plan. No cap on the number of options.
- **Guardrails:**
  - careers only from our checked catalogue
  - cost and income shown as ranges, with source and date
  - never promises a job or salary
  - only institutes on official lists (UGC, AICTE, NCVT)
  - always includes at least one low-cost option and one near-home option
  - big choices (dropping out, high fees, moving city) go to a teacher or parent first

### Eligibility Agent (Find money)
- **Does:** **AI-led with rule veto.** The AI reads each scheme's official text and judges every criterion: met / not met / not sure, citing the clause. The **rules engine** checks hard limits (income, class or course, marks, school or course type, dates) and can veto. If the AI and the rules disagree on something unclear, it goes to a teacher check. Lists missing documents.
- **Why both:** rules alone can't read new schemes; AI alone can miss hard limits. Together, neither slips.
- **Guardrails:**
  - every criterion cites its clause
  - amounts and dates come from the database, not the LLM
  - AI and rules disagree → a person checks (the student's mentor is alerted)
  - only says eligible / not eligible / not sure, never "you will get it"
  - only official .gov.in or National Scholarship Portal links, never asks for a fee
  - if a deadline has passed, says so and shows when the next round opens
- **Our mentor is sharing an eligibility prompt**; fold it in when it arrives.

**Demo example (graduate):** *Central Sector Scheme of Scholarship for College and University Students*: ₹12,000/year for the first three years of a degree (₹20,000 at PG); above the 80th percentile in the Class 12 board; family income up to ₹4.5 lakh; regular course only (not distance or correspondence); not holding another scholarship.
Rahul: B.Com year 2 by distance learning, 85th percentile, family income ₹3 lakh. The AI judges marks and income "met" → "likely". The "regular course only" rule vetoes → Rahul sees "not eligible" with the clause, then the schemes he *does* qualify for.

**School example (used earlier):** NMMSS pays ₹12,000/yr for Classes 9–12; only government, aided or local-body schools; Class 8 exam; 55% in Class 7; income ≤ ₹3.5 lakh. Priya at a private school → the school-type rule vetoes the AI's "likely".

**Numbers:** the student may say "तीन लाख" and the agent sees "three lakh rupees". The agent must convert amounts to numbers (₹3,00,000) and confirm them by read-back before any rule check.

### Proof Checker (Village Missions)
- **Does:** checks mission proof: photo, place, time, and the photo's metadata (camera, editing app, Content Credentials, an AI tool named in the file) for signs it was made or edited by AI (Qwen2.5-VL for the photo, with the profile vision model as fallback; it also says whether the picture looks AI-made). The place is the photo's own GPS, or the phone's location when the proof is sent if the photo has none, against the mission's nearest site (its radius, or the whole village while only the village centre is known). A reused photo is named as another student's, the student's own from another mission, or the one already sent back. It ends with one line worked out in code: "Looks fine" or "Look closely: N things to check".
- **Guardrails:** for Village Missions the employer confirms the work before the credential is given (for the CSR catalogue missions the student's mentor (of the first group they joined) signs before the credential or ₹70 is released); the employer gets the student's first name, class or course, place and card skills, and numbers are shared only after the employer accepts; a reused photo is flagged (a perceptual hash, dHash, of each photo is stored and new ones are matched against it); photos are shown only to the student and the person who confirms (employer or teacher), never in traces, and removed with the profile; a student not known to be 18 or over has the ₹70 held for a guardian. Face blurring is paused for the demo (the AI reports that faces are visible, and photos stay private). "Made by AI" is only ever a hint for the person who signs: metadata is lost when a photo is forwarded on a chat app, invisible watermarks such as SynthID cannot be read by us, and no detector is always right. Detecting photos copied from the internet is out of scope.

### Connector (Door Openers)
- The hackathon employer flow uses the Vonage WhatsApp sandbox and a Vercel inbox. A registered shopkeeper sends a voice note, reviews the extracted details in Kaabil and confirms publication to Village Missions. See [setup and testing](../server/WHATSAPP_JOBS.md).
- **Does:** matches students to mentors, apprenticeships and jobs.
- **Guardrails:** verified people only; a mentor refers only their own mentees (group members or one-to-one chats); the student can report or block. Demo build: phone numbers are shown between mentors and members.

### Teacher Helper (now the mentor view)
- **Does:** helps the mentor: missions to sign, alerts about mentees, jobs to refer to, modules to sell. (The agent keeps its name until the team decides.)
- **Guardrails:** only suggests, the mentor decides; a mentor sees only their own mentees; module payments are simulated and the split is worked out in code.

### Data Updater (background, weekly)
- **Does:** reads scheme and course pages weekly and proposes changes to the rules and data.
- **Guardrails:** a person approves before rules go live; old rules are kept so changes can be undone.

---

## 5. Village Missions and the money

- **Since 2026-11-28 Village Missions are employer jobs:** the employer pays the student directly; Kaabil holds no money and records nothing in the ledger for them. CSR funding now goes through mentors and organisations, who can refer the CSR catalogue missions below.
- Each CSR catalogue mission is CSR-funded at **₹100**: **₹70 to the student, ₹10 to the mentor who signs it, ₹20 to Kaabil** (servers, support, audits). Mentors also earn from modules they sell: 80% to the mentor, 20% to Kaabil (simulated in the demo).
- **CSR:** under Companies Act Section 135, eligible companies spend 2% of average net profit on CSR; Schedule VII covers education and vocational skills. CSR is the "S" in ESG; SEBI's BRSR reporting applies to the top 1,000 listed companies, so funders want verified, auditable outcomes, which missions give them.
- **How it pays for itself:** a ₹1 crore CSR budget = 1 lakh missions at ₹100 = ₹70 lakh to students, ₹10 lakh to mentors, ₹20 lakh to run Kaabil. (This is arithmetic for the business model, not an impact claim.)

---

## 6. Success measures (year 1, one pilot district)

- **70%** of first-time users finish a voice profile within 3 minutes (from app logs).
- **40%** apply for at least one scholarship, scheme or apprenticeship within 90 days (from application status in the app).
- **2×** scholarships actually credited compared with the same pilot schools' count in the previous academic year. The baseline is taken in week one from school records and portal status. Tracked through portal status or bank SMS; 5% audited monthly. (The 2× target was our assumption; the team can change it.)

---

## 7. Tech choices

| Part | Choice | Notes |
|---|---|---|
| App | Flutter | One app, four role views |
| Backend | FastAPI | Phone OTP → JWT |
| Agents | LangGraph + OpenRouter | Guide/Profile implemented; validated structured outputs and bounded fallback |
| Guide | Perplexity Decider Flash through OpenRouter Decisions | Model configurable with `OPENROUTER_DECIDER_MODEL` |
| Profile LLM | Nemotron 3.5 Super VL through OpenRouter | Configurable with `OPENROUTER_PROFILE_MODEL`; Sarvam-105B remains a later option |
| Backup LLM | Qwen3 through OpenRouter | Configurable with `OPENROUTER_FALLBACK_MODEL` |
| Embeddings | BGE-M3 | |
| Database | MongoDB + vector search | Not PostgreSQL. Community edition is SSPL (source-available) |
| Speech to text | Sarvam `saaras:v4` (API) | Decided 2026-11-18 to keep voice inside the backend. At most 30 s per clip. Open models tried earlier: IndicConformer, Whisper |
| Translation | Sarvam `sarvam-translate:v1` (API) for the student's words; `mayura:v1` for Kaabil's replies (respectful, gender-neutral "आप" / "तुम्ही"; `sarvam-translate:v1` picked "करती हैं" or "करते हैं" and mixed in "तुम" / "तू") | No glossary option, so scheme names are locked in our code. Tried earlier: IndicTrans2 (MIT); NLLB was rejected (non-commercial licence) |
| Text to speech | Sarvam `bulbul:v3` (API), speaker `shubh` | `bulbul:v4-flash` is newer. Tried earlier: Indic-TTS, Indic Parler-TTS, Piper (Nikunj's benchmarks) |
| Photo checks | Qwen2.5-VL | Mission proof |
| Safety | Granite Guardian (prompt tricks), Presidio (personal details) | |

IndicConformer, IndicTrans2 and Indic Parler-TTS are **gated** on Hugging Face: log in and accept the conditions on each model page first.

Voice runs on the **server** through Sarvam, not on the phone (the LLM can't work offline anyway; offline is handled by the message queue). Sarvam is a paid cloud API, so student audio and text are sent to Sarvam.

---

## 8. What we learned testing the open voice models (Colab, T4 GPU; before the move to Sarvam)

- **Translation quality is good:** "मी रोज शेतात वडिलांना मदत करतो." → "I help my father in the field every day."
- **Speech to text was accurate** on a Hindi recording; CTC and RNNT gave the same transcript, and names survived into English.
- **Speed:** the first call after loading takes 5–6 s (warm-up); after that a translation took ~0.7 s on GPU. On CPU it was ~10 s. So: load models once at startup, warm up, then serve. Fewer beams (`num_beams=1–2`) is faster.
- **Bug:** IndicTrans2's own model code crashes with transformers 4.57 when caching is on (`'NoneType' object has no attribute 'shape'`). Fix: `use_cache=False` in `generate()`, or use an older transformers (e.g. 4.46.x). We pinned `transformers<5.0.0`.
- **Scheme names get translated literally** ("Central Sector Scholarship" → केंद्रीय क्षेत्र छात्रवृत्ति), so students couldn't find them on the portal. Fix: a **glossary lock**: swap each scheme name for a placeholder code before translating, put the chosen name back after. Numbers like 12,000 came through fine.
- **IndicConformer** downloads ~400 small files the first time (cached after), and runs on CPU unless `onnxruntime-gpu` is installed.
- Colab is fine for testing and the demo (with a cloudflared tunnel for a public URL) but sessions stop and the URL changes; a rented GPU is needed for the pilot.

Working code so far: `kaabil_voice_server.py` (loads the models once; speech-to-text, translation with glossary lock, and a full test flow) and `voice_client.py` (functions for the main backend to call it). Both are starting points; restructure freely.

---

## 9. Risks we've thought about

- **A wrong recommendation could affect a career.** That's why: careers only from a checked catalogue, ranges not promises, big decisions go to a mentor or parent, eligibility cites clauses and the rules engine can veto.
- **Translation changes meaning.** Read-back before acting, locked numbers and scheme names, agents in English only.
- **False claims by students:** mentors sign missions (with the Proof Checker's advice) and vouch for skills; the card itself is not checked.
- **Fake institutes or scams:** only officially listed institutes, only official links, never ask for fees.
- **Scheme rules change:** the weekly Data Updater, with a person approving.
- **LLM down:** automatic fallback to the backup LLM.
- **Patchy network:** the offline queue.

---

## 10. Team preferences and decisions so far

- Use **easy English names**, not Hindi ones, and avoid buzzwords (e.g. no "Kahani" or "Haq").
- Don't use the name "Career GPS". The missions are called **Village Missions**.
- Don't mention BHASHINI in the deck.
- Agent names: Guide, Profile Agent, Career Agent, Eligibility Agent, Proof Checker, Connector, Teacher Helper, Data Updater. Don't rename them without asking the team.
- No fixed cap on career options.
- MongoDB, open-source models for the agents, Sarvam for voice (2026-11-18), one app with role views, simple OTP login.
- Discuss before making big changes to the architecture.

---

## 11. Where things stand

- **Round 2 deck:** `Kaabil_Round2_final_v13.pptx` (14 slides, outside the repo; adds the USPs and an appendix of what is built). Its two architecture diagrams are in `docs/images/` (`system_architecture.png`, redrawn on 2026-11-29 for the new architecture, and `agents.png`), and its app screens in `app_screens.png`. Round 2: 10 min presenting + 5 min Q&A; the demo is optional in Round 2 and mandatory in Round 3.
- **Profile flow draft:** `docs/PROFILE_FLOW.md` (screens, one chat turn end to end, the LangGraph graph, state saved per thread).
- **Voice:** built into the backend through Sarvam and wired into the chat turn when configured. Without Sarvam, OpenRouter handles typed Hindi/Marathi translation. Earlier: IndicConformer + IndicTrans2 tested on Colab; Nikunj's prototype in `voice_models&profiler_agent/` benchmarks on-device speech models and a Profile Agent.
- **Backend:** login, `/me`, the Guide/Profile chat turn, saved-profile reads and signed audio playback are implemented. OpenRouter serves both the Decider and Profile LLM; MongoDB checkpoints and idempotent message storage preserve progress across retries and restarts. Confirmation saves the profile and a Kaabil Card that is shareable at once (no one checks it since 2026-11-28). The card is shown in the student's language (translated once per language with Sarvam, then saved). Students can edit (`PATCH /profile/me`, and class or course and place with `PUT /profile/me/studies`) or delete (`DELETE /profile/me`, including their conversations) their profile. Plan my path (Career Agent) and Find money (Eligibility Agent: 4 schemes from official text, AI judgement with clause quotes, rules engine veto, consent for private facts) work in the chat. Teacher view: a teacher (phone given the role by `seed_users`) makes a class with a join code, students join with it, and the teacher verifies profiles (the card shows verified) or asks for changes, and handles alerts about their own students. General Presidio/Granite integration and the remaining workflows/endpoints are still planned. Setup: `server/LANGGRAPH.md`; contract: `server/openapi.json`.
- **App:** a minimal app (`app/lib/main_profile.dart`): login, Know me by voice, profile, Kaabil Card, Plan my path (chat, paths, path details with cost and pay charts, feedback) and Find money (consent, questions, scholarship results with cited clauses), Village Missions, modules, and a mentor home (groups, chats, missions to sign, jobs to refer to, modules to sell). The teacher home was removed on 2026-11-28. Runs in Chrome for now.
- **Fill any form:** built for the demo (2026-11-28), server and app ("Fill a form" tile on Home): English fillable PDFs; boxes matched by AI from labels only, values from the profile and saved details, one question per missing detail, a preview, then one PDF with documents and a checklist.
- **Village Missions:** employer jobs (2026-11-28): a voice note on WhatsApp becomes a vacancy the employer confirms; students tap "I'm interested", the employer sees their details and accepts or declines, the student sends a photo of the work through the Proof Checker, and the employer confirms it, giving a Proof of Skill on the Kaabil Card. Messages to employers wait as queued until a WhatsApp sender is set up; the employer sees everything in the app. The earlier CSR catalogue (8 missions, teacher-signed, ₹70 / ₹10 / ₹20 ledger, built 2026-11-25) is kept on the server for mentors and is no longer listed for students. The CSR catalogue missions (8 in `server/scripts/data/missions.json`) are signed by the student's mentor (approve or redo, ledger ₹70 / ₹10 / ₹20, payouts simulated) in the mentor's "Missions to sign".
- **In-app alerts:** built (2026-11-28). A daily worker job alerts students about scholarship deadlines (7, 3, 1 and 0 days before) and new Village Missions in their district; mentor messages alert too. The text is in the student's language; Home has a bell with the unread count and an alerts screen. Shown in the app only, no push to the phone.
- **Roadmap:** what is still to build, in priority order (Village Missions first): `docs/ROADMAP.md`.
- **Out of date, to be rebuilt:** the rest of the Flutter app (`app/`), the partner portal (`partner_web/`), `packages/kaabil_core`, and the starter data in `data/`. They follow the earlier PoC plan (SQL database, Hindi module names, 3 + 2 careers).

## 12. Open questions

- Which 3–5 schemes and roughly how many careers go into the demo catalogue? (Now: PM-USP Central Sector, Rajarshi Shahu Maharaj, AICTE Pragati degree and diploma; NMMSS and SC Post-Matric wait for readable official text.)
- Profiles are no longer checked (2026-11-28). Open: how mentors are approved in a pilot, and whether village teachers come back as mentors.
- The mentor's eligibility prompt: how does it fit the AI + rules flow?
- English path for the demo: full voice (Sarvam) or text only?
- API endpoints and data schemas: first draft in `server/` (see `server/README.md`); change them as we build. Security: still to decide.
