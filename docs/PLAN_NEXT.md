# Kaabil: plan for the next features

Proposal, 2026-11-27, Jagdeep Singh, for the whole team to comment on. Nothing here is coded yet. It sits next to
[ROADMAP.md](ROADMAP.md) (Manjeet's built-vs-planned list for the expert review): ROADMAP tracks status and P0 to P2;
this file is the detailed design for the features below. Claim the parts you want to own (section 7). Rule for everything below: proper software practice whatever the size
(retrieval through the database, no stale in-memory copies, tests, docs), and `docs/KAABIL.md` wins on a conflict.

**Focus now:** students, mentors and parents. No new teacher features for now; the teacher keeps signing CSR
missions as built.

**Already built (PR #33):** Village Missions (8 CSR-funded missions, ₹70 / ₹10 / ₹20, teacher signs, ledger,
Proof of Skill) and the Proof Checker (EXIF GPS and time, reused-photo hash, vision model, AI-photo signs). This
plan adds to them and does not replace them.

---

## 1. Summary

| # | Feature | In one line |
|---|---|---|
| 0 | Vector search for careers | Careers matched by meaning (BGE-M3 in MongoDB), not exact words; base for 3, 8, 9 |
| 1 | Fill any form | Student uploads a fillable PDF form; Kaabil fills it in the form's language and adds their documents |
| 2 | Local jobs on WhatsApp | Villagers post paid work to a WhatsApp bot; students take it; they deal directly. Alongside the built CSR missions |
| 3 | Map | Institutes that fit, missions and local jobs, mentors, job counts near the student |
| 4 | Mentors (CSR side) | Organisations give mentors; students chat with them in the app; mentors endorse and refer |
| 5 | Proof Checker, what is left | Place check done; face blurring paused for the demo; reuse it for local jobs, where the employer confirms instead of the teacher |
| 6 | In-app alerts | Deadlines at 7, 3, 1, 0 days; missions, mentor replies, check-ins; shown when the student opens the app (no push) |
| 7 | Parent WhatsApp | Parents opt in, get updates and a menu, in their language, as text or voice |
| 8 | Cost, payback, salary | Net cost after scholarships and stipend, salary range, payback month, with charts |
| 9 | Job counts on the map | Government, apprenticeship, private jobs and local jobs near the student |

**Out:** Account Aggregator, extra "uniqueness" ideas, dropout-risk model.
**Later:** Ask Kaabil (free questions from the catalogue), number check on LLM text, Razorpay, new teacher
features, SMS, reading details from documents (OCR), flat PDF and photo forms, checks and age rules for local jobs.

---

## 2. Decisions so far

| Topic | Decision |
|---|---|
| Forms | Fillable PDFs only for now; answers in the form's language; OCR later |
| Local jobs | A second kind of mission next to the CSR ones: listed at once, no check before listing, no age rules for now; direct between student and employer; Kaabil holds no money (to confirm with the team, see section 9) |
| Local job contact | Student taps "I'm interested"; the employer gets the student's details on WhatsApp and replies Accept; then both get each other's number |
| Mentors | Given by organisations, added by us for now; in-app chat by text or voice; numbers never shared |
| Mentor recommends | Both: an endorsement on the Kaabil Card and a referral to the organisation's openings; we add openings for now |
| Parents | Updates and a menu only; the student enters the number; the parent opts in by sending "JOIN" from a shared link or QR |
| Careers money | Cost minus scholarships the student may receive minus stipend gives net cost; salary range; payback; charts |
| Map, Proof Checker | Recommended defaults (sections 4.3, 4.5) |
| Alerts | In the app only, no push to the phone, for a faster and simpler build (decided 2026-11-27); no Firebase |
| CSR missions | Stay as built in PR #33 (catalogue, teacher signs, ledger) |
| WhatsApp | One number for parents and employers; the bot knows a registered parent by phone |
| Dependencies | Approved in principle (section 6); each is added in the PR that first needs it and noted in the CLAUDE.md change log |

---

## 3. Architecture

```
 Flutter app (student, mentor, partner, teacher)            WhatsApp users (parents, employers)
        │ HTTPS + JWT                                                │
        ▼                                                            ▼
 ┌──────────────────────────── FastAPI (existing) ─────────────────────────────────┐
 │ controllers ─ services ─ repositories ─ MongoDB                                  │
 │ existing: auth, me, chat, profile, careers, eligibility, schemes, teacher        │
 │ new:      forms, documents, local jobs, mentors, chats, map, notifications,      │
 │           parents, whatsapp webhook                                              │
 │ agents (LangGraph / services): Guide, Profile, Career, Eligibility (exist)        │
 │           + Local Jobs bot, Form Filler, Connector; Proof Checker (built)        │
 │ integrations: openrouter, sarvam (exist) + whatsapp, embeddings, storage         │
 └───────────────┬───────────────────────────────────────────────┬─────────────────┘
                 │ jobs collection                               │
 ┌───────────────▼──────────────────────┐        ┌───────────────▼──────────────────┐
 │ Worker process (new)                 │        │ MongoDB (Atlas or atlas-local)    │
 │ deadline alerts, weekly parent       │        │ + vector index (careers, schemes, │
 │ summary, check-ins, job counts,      │        │   profiles), 2dsphere geo index,  │
 │ embeddings refresh, notice watcher   │        │   GridFS for files                │
 └──────────────────────────────────────┘        └──────────────────────────────────┘
```

### Shared pieces (phase 1, everything else uses them)

| Piece | Where | What |
|---|---|---|
| Notification service | `services/notification_service.py`, `repositories/notification_repository.py` | One call to notify a person in the app or (parents) on WhatsApp. Each notification has a unique key (e.g. `deadline:pm_usp:student:7d`), so nothing is sent twice even after a restart. Status: queued, sent, read, failed |
| Worker | `kaabil/worker.py` (own process), `repositories/job_repository.py` | Picks due jobs from `jobs` with a lease (as the chat turn lease), retries with backoff, records the last error. Runs: deadlines daily, parent summary weekly, check-ins daily, job counts daily |
| WhatsApp | `integrations/whatsapp.py`, `controllers/whatsapp.py` | Send template, text, buttons, list, audio; upload media. Webhook: GET verify, POST with `X-Hub-Signature-256` check. Routes a message to the parent flow (registered parent phone) or the mission bot (anyone else) |
| Embeddings | `integrations/embeddings.py` | BGE-M3, 1024 numbers; stored with model and text hash; re-embedded only when text changes |
| File storage | `integrations/storage.py`, `repositories/file_repository.py` | GridFS locally, a bucket when hosted; files encrypted; owner checks; delete on request |
| Indexes | `repositories/mongo.py`, `server/vector/` | Vector index definitions, `2dsphere` on places, missions and mentors |

### New collections (draft)

| Collection | Main fields |
|---|---|
| `notifications` | user or phone, channel, kind, key (unique), text key + values, status, sent_at, read_at |
| `jobs` | kind, run_at, lease_until, attempts, last_error, payload |
| `parents` | student, phone hash + last 4, language, join code, opted_in_at, opted_out_at, menu state |
| `files` | owner, kind (document, form, filled form, proof photo), name, size, hash, encrypted, created_at |
| `documents` | student, type (marksheet, aadhaar, income, caste, bank, photo...), file, masked number, checked |
| `forms` | student, uploaded file, fields (name, label, type, choices), answers, language, status, filled file |
| `local_jobs` | employer phone hash + last 4, name, title, work, skills, place (GeoJSON point + village), days, pay, photos, status, created_at |
| `local_job_interests` | job, student, status (sent, accepted, declined), contact shared at |
| `organisations` | name, type (NGO, company), verified, contact, district |
| `mentors` | user, organisation, career ids, district + point, languages, help offered, active |
| `mentor_chats`, `mentor_messages` | student, mentor; message text, voice file, language, translated text, created_at |
| `openings` | organisation, title, kind (job, internship, task), place, skills, career ids, link, open until |
| `referrals`, `endorsements` | mentor, student, opening or skill, note, status |
| `places` | kind (ITI, polytechnic, college), name, course list, district, point, approximate, source, checked_at |
| `job_counts` | district, career id, kind (government, apprenticeship, private, mission), count, source, counted_at |

### New roles
`mentor` (exists, now used), `partner` (organisation; screens later), `admin` (Kaabil team: adds organisations,
mentors, openings). Employers use WhatsApp only and never log in.

---

## 4. Feature plans

### 4.0 Vector search for careers
**Built (2026-11-27).** Seeds embed careers and schemes; Know me embeds the profile on save and edit; Plan my
path searches with `$vectorSearch` (filters `active` and reachable `levels`) and reads the catalogue every turn.
Details and the list of changes to the Career Agent: `server/LANGGRAPH.md`.

- **What:** careers matched by meaning, so "I like fixing phones" finds "electronics repair". Fixes ranking today
  (exact word match on tags, catalogue loaded once at startup).
- **How:** seed scripts embed each career and scheme; Know me embeds the profile on save or edit. Plan my path
  runs `$vectorSearch` on the profile vector with hard filters (level, active) in the query, then `career_rules`
  on those results, then the LLM picks and explains as now. The tag word count and the startup load go.
- **Changes:** `career_repository.py`, `career_runtime.py`, `chat_service.py`, `seed_careers.py`, `seed_schemes.py`,
  `profile_repository.py`; `docker-compose.yml` and CI to `mongodb/mongodb-atlas-local`.
- **Done when:** a re-seed shows at once without a restart; a test shows a synonym match; a live check with BGE-M3
  finds mobile repair for "fixing phones" (done 2026-11-28).

### 4.1 Fill any form
**Built for the demo, server and app (2026-11-28):** English fillable PDFs only; no Hindi or Marathi (pypdf does
no text shaping), and Aadhaar and bank numbers are stored like other details. Details: `server/README.md`.

- **What:** the student uploads a blank fillable PDF form from any scheme, college or office; Kaabil returns it
  filled, in the form's language, with their documents attached.
- **Flow:**
  1. Upload; a flat PDF or photo is refused for now with a clear message.
  2. Code reads the form's fields (name, label, type, choices).
  3. A model maps each field to a known fact (name, date of birth, class or course, college, place, income, marks);
     it sees only field names and labels, never the student's data.
  4. Code fills values from the profile and confirmed facts; translates into the form's language with Sarvam.
  5. Kaabil asks for what is missing, one question at a time (voice works).
  6. Preview; the student fixes any field and confirms.
  7. Filled PDF, then the student's documents as pages, then a checklist.
- **Documents:** uploaded once, encrypted, reused across forms, deleted on request. Aadhaar masked (last 4 only).
- **API:** `POST /documents`, `GET /documents`, `DELETE /documents/{id}`; `POST /forms` (upload),
  `GET /forms/{id}` (fields, answers, missing), `PATCH /forms/{id}` (answers), `POST /forms/{id}/fill`,
  `GET /forms/{id}/pdf`.
- **App:** My documents; Fill a form (upload, questions, preview, download and share).
- **Risk:** Devanagari text in PDF fields needs a font that supports it and proper shaping; test early with real
  Marathi and Hindi forms.
- **Done when:** sample forms (English, Hindi, Marathi) fill correctly; no student data in any model input.

### 4.2 Local jobs on WhatsApp (next to the built CSR missions)
**Status (2026-11-28):** built, as Village Missions. Posting by voice note (Diwansu, PR #39); hires, the
employer's accept or decline, proof through the Proof Checker and the employer's confirmation in the app
(`job_hires`). Left: sending the WhatsApp messages (they wait as queued; needs Vonage keys), employer
replies on WhatsApp, and a location for each vacancy so the place check works for jobs.
- **What:** villagers and local businesses post paid work; students take it; they deal directly. The built CSR
  missions (catalogue, teacher signs, ₹70 / ₹10 / ₹20 ledger) stay as they are; local jobs are a second kind.
- **Flow:**
  1. The employer messages Kaabil's WhatsApp number (text or voice; Marathi, Hindi or English; Sarvam speech to
     text and translation).
  2. The Local Jobs bot asks for what is missing: work, place (village, or a shared location), days, pay, skills,
     photos, contact name. It reads the job back; the employer taps Post.
  3. Listed at once (no check, no age rules for now).
  4. Students see matching local jobs (by skills, path and distance) in the Village Missions screen, in their own
     tab, and on the map; "I'm interested".
  5. The employer gets the student's first name, class or course, place and Kaabil Card skills on WhatsApp, with
     Accept and No buttons.
  6. On Accept, both get each other's number. Kaabil holds no money and takes no cut; nothing goes in the ledger.
  7. When done, the student sends a photo through the built Proof Checker; the employer confirms on WhatsApp
     (instead of the teacher), which gives a Proof of Skill.
- **Data:** new `local_jobs` and `local_job_interests` collections; proof reuses the built `mission_tasks` flow
  with a "confirmed by employer" step. The built `missions` collection is not changed.
- **API:** `GET /local-jobs` (near me, filters), `GET /local-jobs/{id}`, `POST /local-jobs/{id}/interest`,
  `GET /local-jobs/mine`; the bot works through the WhatsApp webhook.
- **App:** a "Local jobs" tab in `mission_screens.dart`, details, "I'm interested", status, submit proof.
- **Done when:** a job posted by voice in Marathi appears in the app; Accept shares numbers; no number is shared
  before Accept; CSR missions behave exactly as before.

### 4.3 Map (defaults)
**Built (2026-11-28, Nikunj), server side**:
- `GET /map`, `GET /places/{id}`, `GET /jobs/counts` (4.9, from Kaabil's own data for now)
- district centres for students without location
- `nearby` on plan cards

App: a Near me section on Home (`flutter_map`, district first, then the device's position once allowed). See `server/README.md`, Near me.

- **What:** one map with filters: Institutes that fit the student's paths, Missions, Mentors, Jobs (4.9).
- **How:** centred on the student's taluka from the profile; the phone's location only if the student allows it.
  MongoDB `2dsphere` "near" queries. Mentors shown by area, never an exact address.
- **Data:** ITIs (NCVT), polytechnics (AICTE), colleges (UGC or AISHE), Maharashtra first; coordinates looked up
  once and stored; "approximate" when only the taluka is known; source and date on each place.
- **API:** `GET /map?kinds=institutes,missions,mentors,jobs&near=lat,lon&radius_km=`; `GET /places/{id}`.
- **App:** `flutter_map` with OpenStreetMap tiles; markers by kind; tap for a card; list view below.

### 4.4 Mentors (CSR side)
**Built (2026-11-28, Nikunj)**, as cohorts: each mentor runs groups with a group chat, one-to-one chats, endorsements and referrals. Demo build, open by design: phone numbers are shown between mentors and members (see `server/README.md`, Mentors and cohorts). App: Mentors tile for students, and a mentor view (cohorts, chats with voice notes, Call, endorse, refer).

- **What:** NGOs and companies give mentors who guide students and refer them to openings. This is the CSR side
  and the money model (organisations pay for verified, skill-proven students; no prices now).
- **How:**
  1. Admin adds organisations, their mentors and openings (seed script now; partner screens later).
  2. Students find mentors by path, language and area (list and map) and start a chat.
  3. In-app chat by text or voice; a voice note is turned to text and translated for the other person (Sarvam).
     Numbers never shared.
  4. A mentor can endorse a skill (shown on the Kaabil Card) and refer the student to an opening.
- **API:** `GET /mentors`, `GET /mentors/{id}`, `POST /mentor-chats`, `GET /mentor-chats`,
  `GET/POST /mentor-chats/{id}/messages`, `POST /endorsements`, `GET /openings`, `POST /referrals`;
  mentor side: `GET /mentor/chats`, `GET /mentor/students/{id}` (only students who chatted with them).
- **App:** Mentors list and profile; chat; mentor home (chats, students, endorse, refer).

### 4.5 Proof Checker: what is left
Groundwork (2026-11-28): `mission_sites` gives each mission a village, a GPS point and a radius (shown on the map as Gaon Missions). A location check can compare the photo's EXIF GPS with the site.

- **Built (PR #33):** EXIF GPS and time, reused photo by perceptual hash (dHash), a vision model on the task, faces
  visible, signs of AI-made photos; advice only, the teacher decides.
- **Built (2026-11-28):**
  - Place: the photo's EXIF GPS (with its own accuracy, at most 100 m added), else the phone's location sent with
    the proof (optional `lat`, `lng`, `accuracy_m`), against the mission's nearest active site (`$geoNear`); its
    `radius_m`, or 1 km while the site is only the village centre (`approximate`). A phone-only location far from
    the site is a note, not a red flag: the student may have sent it later from home.
  - Reuse through an index: the 64-bit dHash is stored as 8 one-byte bands (`photo_hash_bands`); photos within 6
    bits always share a band, so only those are compared. It says whose photo it was (another student's, the
    student's own for another mission, or the one sent back for a redo). Older photos get bands at startup.
  - Time in the zone the photo records (`OffsetTimeOriginal`), India time when there is none.
  - `look` (fine or closely) and `summary` ("Looks fine" or "Look closely: N things to check") worked out in code
    from the serious findings.
- **Paused for the demo:** face blurring (photos stay private to the student and the person who confirms).
- **Left:** local jobs (4.2): the same checks, then the employer confirms on WhatsApp instead of the teacher, with
  the summary in the message.
- **Done when:** a local job's Proof of Skill needs the employer's yes.

### 4.6 In-app alerts
**Built (2026-11-28, Jagdeep Singh):** daily deadline alerts (7, 3, 1, 0 days) from each student's latest
Find money check and the scheme catalogue; alerts for new Village Missions in the student's district; mentor
message alerts; text in the reader's language from `text_key` and `values`; a bell with the unread count on Home
and an alerts screen where a tap opens the right screen. Not yet: local jobs, "form ready" and check-ins.
- **What:** deadline alerts at 7, 3, 1 and 0 days to go (scheme catalogue and official notices), never twice; also
  new matching missions and local jobs, mentor replies, a form ready, check-ins ("Did you apply for X?").
- **How (decided):** shown in the app only, when the student opens it: a bell with a count on Home and an alerts
  screen. No push to the phone and no Firebase, for a faster and simpler build. The worker creates the alerts each
  day; the notification service stores each once.
- **API (built in phase 1):** `GET /notifications`, `POST /notifications/{id}/read`.
- **App:** bell and count on Home, alerts screen, tap opens the right screen.

### 4.7 Parent WhatsApp
- **Opt-in:** the student enters the parent's number and language; the app gives a link or QR to share. The parent
  taps it and sends "JOIN" with a code. Only then are updates sent (WhatsApp rule).
- **Menu (list message):** progress; career paths; scholarships; deadlines; missions; hear as voice; language; stop.
- **Automatic:** weekly summary (approved template), events: profile done, new plan, deadline near, mission done.
- **Text and voice:** written by code from saved data, translated with `mayura:v1`, spoken with `bulbul:v3` and sent
  as audio.
- **Privacy:** never the student's private answers (income, caste, gender) or story text; the student sees what is
  shared and can remove the parent.
- **API:** `POST /me/parents`, `GET /me/parents`, `DELETE /me/parents/{id}`; the rest through the webhook.
- **Done when:** a parent gets nothing before JOIN; STOP ends all messages; a test checks private facts never
  appear.

### 4.8 Cost, payback and salary
- **Status: built (2026-11-27).** Data in `server/scripts/data/career_money.json` for 55 of 59
  paths: 18 drafted on 2026-11-27, 37 more on 2026-11-28 (mostly estimates from news and college-listing sites;
  Maharashtra pay scales, PSI pay, the UGC academic scale, ITI fees and free PMKVY, Suryamitra and RSETI training
  from official pages). Private jobs use the Zone III minimum wage as starting pay. AI engineer, lab technician,
  sports coach and rural development have no sourced figures yet and are left out. Drafted from public pages,
  so **a person must still check it** before a pilot. Details: `server/README.md`, "Cost, payback and salary".
- **What:** for each path: cost, scholarships the student may receive, net cost, salary range, payback month.
- **Data (catalogue additions per route):** course fees, exam fees, materials, months of study, stipend while
  training, where (for travel or hostel); salary start low and high, and after 3 to 5 years; each figure with
  source, date and official or estimate. Assumptions (fare per km, hostel per month, study days) in one checked
  table.
- **Maths (code only):** cost = fees + exams + materials + travel or hostel; scholarships = schemes the student is
  eligible for (lower end of a range), "need checking" ones shown apart; net cost = cost - scholarships - stipend;
  payback = first month when earnings since starting work cover the net cost, at low and typical pay.
- **Charts (`fl_chart`):** cost bar (cost, scholarships, stipend, net cost); salary range bar; payback line (spent
  versus earned, the crossing marked).
- **API:** `GET /careers/{id}/cost` (for the signed-in student); also on the plan cards.
- **Done when:** every number traces to a source; a test checks the maths; no number comes from the LLM.

### 4.9 Job counts on the map
- **What:** counts near the student by kind: government recruitments, apprenticeships, private jobs, missions,
  filtered to the student's paths; refreshed daily by the worker.
- **First:** check which sources allow their data to be used and how (NCS, NAPS, Mahaswayam, recruitment notices);
  no scraping against a site's terms.
- **API:** part of `GET /map` (`kinds=jobs`), and `GET /jobs/counts`.

---

## 5. Build order

| Phase | Work | Parallel agents |
|---|---|---|
| 1 | Shared pieces: notification service and worker; WhatsApp integration and webhook; file storage; embeddings and indexes | 3: (notifications + worker), (WhatsApp), (storage + embeddings + indexes) |
| 2 | 4.0 vector search; 4.8 cost, payback, charts | 2 |
| 3 | 4.6 in-app alerts; 4.7 parent WhatsApp | 2 |
| 4 | 4.1 fill any form; 4.2 local jobs bot; 4.5 Proof Checker | 3 (4.5's employer step after 4.2) |
| 5 | 4.4 mentors; 4.3 map; 4.9 job counts | 3 |

Each piece: its own branch and PR, tests, docs and the CLAUDE.md change log in the same PR, OpenAPI regenerated.
Parallel agents work in separate worktrees; no two touch the same files. Every phase ends with a live check in
the browser.

## 6. Dependencies and accounts

| Item | For | Notes |
|---|---|---|
| Meta WhatsApp Business Cloud API | 4.2, 4.7 | Business verification, a phone number, approved templates |
| `flutter_map` (+ OpenStreetMap tiles) | 4.3 | Follow the tile usage policy; a tile provider for heavy use |
| `fl_chart` | 4.8 | |
| PDF library (server), e.g. `pypdf` | 4.1 | Read and fill form fields; Devanagari rendering to test |
| `opencv-python-headless` | 4.5 | Face blur, paused for the demo (Pillow is already in; the reused-photo hash is built) |
| BGE-M3 embeddings (hosted API through `httpx`) | 4.0 | Check OpenRouter's embeddings first (we have a key) |
| `mongodb/mongodb-atlas-local` image (~1 GB) | 4.0, 4.3 | Local and CI; Atlas for the hosted demo |
| A file bucket when hosted | 4.1, 4.5 | GridFS locally |

## 7. Owners (to fill in)

| Part | Owner |
|---|---|
| Shared pieces (phase 1) | |
| 4.0 vector search (touches the Career Agent) | Jagdeep Singh (built) |
| 4.1 fill any form | |
| 4.2 local jobs bot, 4.5 Proof Checker | Manjeet to review (built missions) |
| 4.3 map, 4.9 job counts | Nikunj |
| 4.4 mentors | Nikunj |
| 4.6 in-app alerts, 4.7 parent WhatsApp | |
| 4.8 cost, payback, charts (data needs a checker) | |
| App screens and design (Ritika's boards) | |

## 8. Testing
- Unit tests with fakes for models, embedder, WhatsApp and Sarvam (as today).
- MongoDB with vector and geo indexes in CI.
- Worker jobs on a fake clock: nothing sent twice; failures retried.
- WhatsApp webhook with signed sample payloads; parent opt-in and STOP; private facts never reach a parent.
- Form filling on sample fillable forms in English, Hindi and Marathi.
- Live browser checks per phase and a full demo run at the end.

## 9. Open questions for the team
- Who owns which part (section 7)?
- Which organisations and mentors do we start with, and who collects their details?
- Who checks the cost and salary data (55 paths drafted from public pages, most as estimates; 4 still have none)?
- Which official sources can we use for job counts (4.9)?
- Local jobs next to CSR missions: does the team agree on the two kinds (direct and unpaid by Kaabil, versus
  CSR-funded and teacher-signed)? It changes the pitch line "Kaabil pays the student" only for local jobs.
- When do checks and age rules for local jobs come back (needed before any real pilot with minors)?
- No new teacher features now, but CSR missions still need the teacher to sign: is that fine for the demo?
