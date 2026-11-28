# Kaabil server

For the WhatsApp sandbox, employer review and student job feed, follow [the voice-note demo setup](WHATSAPP_JOBS.md).

FastAPI backend, layered as controller, service, repository. Login and accounts, the **Guide, Profile (Know me), Career (Plan my path) and Eligibility (Find money) LangGraph workflows**, the teacher view, and **Village Missions with the Proof Checker** work. Employers can publish vacancies from WhatsApp voice notes. Door Openers and the CSR partner view are next (see [docs/ROADMAP.md](../docs/ROADMAP.md)). Agent calls use OpenRouter; text works with one OpenRouter key, and optional Sarvam provides voice. See [LANGGRAPH.md](LANGGRAPH.md) for setup and an end-to-end walkthrough.

## Layout: controller, service, repository

```
kaabil/
  main.py          starts the app and mounts every controller
  controllers/     HTTP only: read the request, check the role, call one service, return a DTO
  services/        business logic; calls repositories and integrations, turns models into DTOs
  repositories/    the only code that talks to MongoDB; takes and returns models
  models/          what MongoDB stores: one class per collection, with its indexes
  dto/             request and response bodies the app sends and receives
  shared/          types every layer uses (languages, rupees, facts, profile fields, Kaabil Card...)
  integrations/    OpenRouter and Sarvam clients; Guide/Profile graph and agent output contracts
  core/            errors, login token, who may call an endpoint
vector/            Atlas Vector Search index definitions (JSON), next to kaabil/; see vector/README.md
```

A request goes controller, then service, then repository, then MongoDB, and the answer comes back the same way. `tests/test_layers.py` fails if a layer imports one it may not:

| Layer | May import |
|---|---|
| controllers | services, dto, core, shared |
| services | repositories, models, dto, integrations, core, shared |
| repositories | models, core, shared |
| dto, models, integrations | shared only |

`worker.py` is a second process next to the API (see Notifications and the worker below).

`chat_service.py` runs an authenticated turn and commits its result. `chat_repository.py` owns conversation leases, cached replies and teacher alerts. `profile_repository.py` saves a confirmed profile once. The MongoDB checkpointer has its own client in `repositories/checkpoints.py`.

## Who uses what

| You work on | Use | Where |
|---|---|---|
| Flutter app | the API contract | [`openapi.json`](openapi.json) (generated); bodies in `kaabil/dto/` |
| LangGraph agents | running Guide/Profile graph, Decider questions, structured agent outputs | `kaabil/integrations/graph/`, `kaabil/integrations/agents/` |
| Voice | speech to text, translation, text to speech through Sarvam | `kaabil/services/voice_service.py`, `kaabil/integrations/sarvam.py` |
| MongoDB | 26 application collections; two library-owned checkpoint collections; GridFS bucket `file_blobs` | `kaabil/models/`, `kaabil/repositories/checkpoints.py` |
| Stored files, embeddings, vector search | encrypted files, BGE-M3 vectors, search index setup | `kaabil/services/file_service.py`, `kaabil/integrations/embeddings.py`, `vector/` |
| WhatsApp | client (text, template, buttons, list, audio, media), webhook, handler registry for bots | `kaabil/integrations/whatsapp.py`, `kaabil/services/whatsapp_service.py`; see [WHATSAPP.md](WHATSAPP.md) |
| WhatsApp employer vacancies | Vonage or Twilio sandbox inbox, voice note to a private draft, employer publishes, student feed and interest | `kaabil/integrations/whatsapp_relay.py`, `kaabil/services/employer_job_service.py`; see [WHATSAPP_JOBS.md](WHATSAPP_JOBS.md) |
| Anything | shared types | `kaabil/shared/common.py`, `kaabil/shared/domain.py` |

## Database and login

- **MongoDB** runs locally in Docker: `docker compose up -d` (from `server/`) starts `mongodb/mongodb-atlas-local` (MongoDB 8.0 with Atlas Search, about 1 GB to download). The app connects at startup (`MONGO_URL`, default `mongodb://localhost:27017/?directConnection=true`; the image is a one-node replica set, so keep `directConnection=true`) and creates every collection's indexes, then the vector search indexes from `vector/`. On plain `mongo:8` the vector indexes are skipped with a log line and everything else works.
- **Login while prototyping:** `POST /auth/verify` with any Indian phone and the fixed code `1234` (`DEV_OTP`). No SMS is sent.
  - A phone with an account logs in with that account's role, so a mentor's phone sees the mentor view.
  - A new phone becomes a student.
  - Give phones their roles with `uv run --env-file .env python -m scripts.seed_users scripts/seed_users.example.json` (safe to re-run).
- The answer has `access_token` (a 72 h JWT). Send it as `Authorization: Bearer <token>`; the role is re-read from the database on every call.
- Working now: `POST /auth/otp`, `POST /auth/verify`, `GET/PATCH /me`, `POST /me/consent`, `POST /chat/turn`, `GET/PATCH/DELETE /profile/me`, `PUT /profile/me/studies`, `GET /cards/{share_code}`, `POST /profile/me/facts`, `GET /careers/me`, `GET /careers/{career_id}`, `GET /careers/{career_id}/cost`, `POST /careers/me/feedback`, `GET /eligibility/me`, `GET /schemes`, `GET /schemes/{scheme_id}`, `POST /me/class`, `GET /missions`, `POST /missions/{mission_id}/accept`, `POST /missions/{mission_id}/proof`, `GET /missions/tasks/{task_id}/photo`, `GET /mentor/missions`, `POST /mentor/missions/{task_id}/decide`, `GET /mentor/jobs`, `GET /mentor/mentees`, `GET/POST /mentor/modules`, `PATCH /mentor/modules/{module_id}`, `GET /modules`, `GET /modules/{module_id}`, `POST /modules/{module_id}/buy`, `GET /notifications`, `GET /notifications/unread-count`, `POST /notifications/{notification_id}/read`, `GET/POST /whatsapp/webhook`, the older teacher endpoints (`/teacher/classes`, `/teacher/students`, `/teacher/alerts`), and signed `GET /chat/audio/{token}` playback.

## Student profile and Kaabil Card

- The profile is made by the "Know me" interview (`POST /chat/turn`, see `LANGGRAPH.md`) and saved when the student agrees at the read-back, with `status=saved`. No one checks it (since 2026-11-28).
- The **Kaabil Card** is made at the same moment, with a share code. `GET /cards/{share_code}` shows it to anyone (first name, class or course, place, strengths, interests, goals, proud moment) at once. The code stays the same when the student redoes the interview or edits the profile.
- The card is saved in English. `GET /profile/me`, `PATCH /profile/me`, `PUT /profile/me/studies` and `GET /cards/{share_code}` take `?lang=hi` or `mr` and return the card's words in that language (`card.lang`). Each language is translated once with Sarvam and saved with the profile (`card_text`), and again only when the card changes. Shared links default to English. If Sarvam fails, the English card is returned and nothing is saved. The five fields and studies stay in English.
- Know me asks first which class or course the student is in and where (outside the five questions). Once agreed, these are confirmed facts on the profile (`studies` in `GET /profile/me`) and on the card.
- `PATCH /profile/me` replaces the five fields; `PUT /profile/me/studies` replaces class or course and place (send every value; null clears one). Either way the card is rebuilt and shared at once.
- `DELETE /profile/me` removes the profile, the card (its link stops working), the student's threads, messages and saved graph state. Mentor notifications about the student go too. It answers 409 while a message is still being processed.
- `ENV=prod` refuses the fixed code, the development `JWT_SECRET` (and any under 32 characters), the development `PHONE_SALT` and a missing `FILE_ENCRYPTION_KEY`.

## Mentor view (replaced the teacher view on 2026-11-28)

- **Who signs:** the student's main mentor, the mentor of the first group (cohort) they joined as a member, signs their Village Missions and gets the ₹10 share. A student in no group gets 409 `join_mentor_first`. `GET /missions` has `has_mentor`. `GET /mentor/missions` lists photos from the mentor's current mentees; `POST /mentor/missions/{task_id}/decide` approves (ledger: student, mentor, Kaabil) or asks for a new photo with a note; the student is told in the app (`mission_decided`).
- **Alerts:** distress in a chat, a scholarship check where the rules and the AI differ, and a photo to sign reach every mentor of the student as in-app notifications (`services/mentor_alerts.py`, kinds `distress`, `eligibility_check`, `mission_to_sign`; a tap opens the student or Missions to sign). Each is stored once per mentor and subject.
- **Jobs and referrals:** `GET /mentor/jobs` lists organisations' openings and employers' published WhatsApp vacancies (`employer_jobs`) in one shape (`source`: `opening` or `employer_job`), the mentor's paths and district first, each with the mentees already referred. `GET /mentor/mentees` lists the students under the mentor (group members in the order they joined, then one-to-one chats), each with phone, groups, `joined_at`, `has_card`, `proofs`, `to_sign`, `referrals` and `vouched`. `POST /referrals` takes `opening_id` or `employer_job_id` (exactly one); only mentees (403 `not_your_mentee`); the same mentee and job again returns the first referral; the student is alerted.
- **Modules:** `POST /mentor/modules` (title, about, paths, language, price ₹0 to ₹5000, 1 to 20 lessons with an optional link), `GET /mentor/modules` (modules, sales, earnings), `PATCH /mentor/modules/{id}` (own only; `active: false` stops new sales, buyers keep it). Students: `GET /modules` (their plan's paths first, then their mentors' modules; lesson text only once owned), `GET /modules/{id}`, `POST /modules/{id}/buy`. Demo build: payment is simulated; each purchase is written once to `module_purchases` with the split (80% mentor, 20% Kaabil, `shared/modules.py`) and the mentor is alerted.
- Profiles are not checked: `/teacher/profiles` and the verify endpoint are gone, the card has no `verified` field, and older profiles (`waiting_teacher`, `verified`, `changes_requested`) read as `saved`. Older mission tasks and ledger entries signed by a teacher read with the teacher as `mentor_id` / payee `mentor`.

## Teacher endpoints (older)

- Kept for older data; the app no longer opens for teacher accounts.
- A teacher (a phone given the `teacher` role by `seed_users`) makes a class with `POST /teacher/classes` and gets a 6-character join code; `GET /teacher/classes` lists them with the code and how many students joined.
- A student joins with `POST /me/class` and the code (a wrong code is `class_not_found`). `GET /me` then shows `school_class`.
- `GET /teacher/alerts` lists open alerts made before 2026-11-28 about students still in the teacher's classes; `POST /teacher/alerts/{id}/close` closes one.
- A teacher never sees another teacher's students (404).

## Stored files

Building blocks for forms, documents, proof photos and voice notes; no endpoint uses them yet.

- `services/file_service.py`: `save(owner, kind, name, content_type, bytes)`, `read(owner, id)`, `info`, `for_owner`, `delete(owner, id)` and `delete_owner(user_id)` for "delete my data". Errors are `ApiError`s an endpoint can pass straight on.
- Kinds and limits (`shared/files.py`): `document` (PDF, JPEG, PNG; 5 MB), `form` (PDF; 5 MB), `filled_form` (PDF; 15 MB), `proof_photo` (JPEG, PNG, WebP; 8 MB), `voice_note` (WAV, MP3, OGG, WebM, M4A; 5 MB). The first bytes must match the content type (`file_type_mismatch`); names are cut to their last path part.
- Bytes are encrypted with AES-256-GCM (the file id bound in, a new nonce each time) before they reach the store, GridFS bucket `file_blobs` locally (`integrations/storage.py`, `FileStore` protocol; a cloud bucket can replace it later). What the file is (owner, kind, name, type, size, sha256 of the plain bytes) is in `files`; the hash is checked on every read.
- Only the owner reads or deletes a file; anyone else gets the same 404 as for a missing file.
- `FILE_ENCRYPTION_KEY`: 32 random bytes, URL-safe base64. Make one with `uv run python -c "from kaabil.integrations.storage import generate_key; print(generate_key())"`. Required in prod; without it, saving and reading answer `file_storage_off` (deleting still works). Never change it once files exist.

## Embeddings and vector search

- `integrations/embeddings.py`: `EmbeddingsClient.embed(texts)` calls an OpenAI-compatible `/embeddings` API in batches (`EMBEDDING_BATCH_SIZE`, default 32) and checks every vector has 1024 numbers. Errors are `EmbeddingError` (`EmbeddingDimensionError` for a wrong size). `services/embedding_service.make_embedder(settings.embeddings)` returns None when it is not configured.
- Defaults: OpenRouter (`https://openrouter.ai/api/v1`, model `baai/bge-m3`), with `EMBEDDING_API_KEY` or else `OPENROUTER_API_KEY`. Set `EMBEDDING_API_URL` empty to turn embeddings off.
- Save each vector with `embedding_model` and `embedding_hash = text_hash(text)`; `is_current(hash, model, text, model)` says whether to embed again. `FakeEmbedder` gives deterministic vectors for tests.
- `vector/*.json` define the vector indexes for `careers`, `schemes` and `profiles` (`embedding`, 1024, cosine, plus filter fields). `repositories/search_indexes.py` creates or updates them at startup when the server has search. Geo indexes are declared like any other: `Index(name="point_geo", keys=(("point", "2dsphere"),))`.
- Plan my path finds careers by meaning: `scripts/seed_careers.py` and `seed_schemes.py` embed every entry (only changed text again; with no embedder set up they stop and write nothing), Know me embeds the profile on save and edit (`services/profile_vectors.py`; a failure never stops the save), and `CareerRepository.search` runs `$vectorSearch` on `careers_embedding` with `active` and `levels` filters. The catalogue is read on every suggestion, so a re-seed needs no restart. Details: `LANGGRAPH.md`.

## Notifications and the worker

- **One call notifies a person:** `NotificationService.notify(key=..., kind=..., channel=..., text_key=..., values=..., user_id=...)` (`services/notification_service.py`). A parent without an account is addressed by phone hash and last 4 digits instead of `user_id` (WhatsApp only).
- **Never twice:** `key` is unique in `notifications` (for example `deadline:pm_usp_csss:<student>:2026-11-30:7d`). The same key again returns the stored notification and sends nothing, also after a restart or from two workers at once.
- **Words per language:** a notification stores `text_key` and `values`, not text. The server writes the words when it is read, in `?lang=` or else the account's language, from hand-written templates in `shared/notification_texts.py` (en, hi, mr; respectful, gender-neutral "you"; no translation call). Scheme names, people's names and group names go in as they are; mission titles come from the catalogue in the reader's language (`values.mission_id`). An unknown key or a missing value shows a plain "You have a new alert", never a broken sentence; a test checks every key the code stores has all three languages. `values` never hold private answers (income, caste, gender).
- **Tap targets:** each notification has `target` (`{screen, id}`: scheme, mission, conversation, cohort, card or mentors), worked out in code from `kind` and the ids in `values`; the app opens that screen.
- **Channels:** `in_app` is stored only (shown as sent) and seen when the person opens the app; there is no push to the phone, by design (simpler; decided 2026-11-27). `whatsapp` (for parents) waits as `queued` until the WhatsApp integration gives the service a sender. A failed send is saved as `failed` with the error, never raised.
- **API:** `GET /notifications?limit=20&before=<id>&lang=` lists your notifications on every channel with `text` and `target`, newest first (pass `next_before` for older ones); `GET /notifications/unread-count` (the bell on Home); `POST /notifications/{id}/read`. Students, teachers and mentors; each sees only their own (404 otherwise). Deleting the profile deletes the student's notifications.
- **Worker:** `uv run --env-file .env python -m kaabil.worker` runs background jobs from the `jobs` collection (`services/job_service.py`). A worker claims a due job with one atomic update and a lease (5 minutes; a job's time limit is 4), so two workers never run the same job, and a late result after the lease ran out is not saved. A failed run is retried after 30 s, 60 s, 120 s... (at most an hour), up to `max_attempts` (5), then marked `failed` with `last_error`. A job with `every_s` repeats on its own rhythm (missed turns are skipped, not run in a burst) and is scheduled under a stable id, so scheduling it again changes nothing. Ctrl+C or SIGTERM lets the running job finish, then the worker stops. Registered jobs (`HANDLERS` and `RECURRING` in `job_service.py`): `heartbeat` (every 5 minutes, one log line) and two daily alert jobs in `services/alert_jobs.py`, first run at the next 00:05 India time and then every 24 hours:
  - `deadline_alerts`: schemes in the catalogue closing within 7 days, then each student's latest Find money check with one of them as eligible or not sure (index on `results.scheme_id`). One alert per scheme, student, closing date and step: 4 to 7 days left is the 7 day alert, 2 to 3 the 3 day, then 1 and 0, so a missed day is caught up and worded with the real days left. Dates come from MongoDB only.
  - `mission_alerts`: missions the seed first added in the last 14 days (`missions.added_at`, kept across re-seeds; missions seeded before it have none and never alert). A student gets one alert per mission when they are in a class, signed up before it was added, have not taken it, and it has a site in their district (profile district, else the account's, matched through the district gazetteer); a mission with no site is open to every district. Students are read in batches of 200.

## Voice (Sarvam)

Voice runs inside the server through Sarvam's API; there is no separate voice service.

| Step | Sarvam model | Where |
|---|---|---|
| Speech to text, in the student's language | `saaras:v4` (at most 30 s per clip) | `VoiceService.hear()` |
| Translate the student's words to simple English for the agents | `sarvam-translate:v1` | `hear()` |
| Translate Kaabil's reply into Hindi or Marathi | `mayura:v1` (Hindi formal, Marathi classic-colloquial): respectful, gender-neutral "आप" / "तुम्ही". Longer than 1,000 characters: `sarvam-translate:v1` | `say()` |
| Text to speech | `bulbul:v3`, speaker `shubh` | `VoiceService.say()` |

- English speakers skip translation. Scheme names are locked before translating (`services/glossary.py`), and numbers are turned into words before speaking (`services/numwords.py`, from Nikunj's prototype).
- The app should record at most 30 seconds per answer; longer WAV clips are refused before calling Sarvam.
- Setup: `cp .env.example .env`, put your key in `SARVAM_API_KEY`. Without a key the server still starts; voice is just off.
- Try it: `uv run --env-file .env python -m scripts.try_voice --audio answer.wav --lang hi` (writes the spoken reply to `reply.wav`).
- Wired into `POST /chat/turn` when `SARVAM_API_KEY` is set. Replies have a five-minute signed audio link. Without Sarvam, Hindi/Marathi typed messages and replies are translated by OpenRouter; English skips translation. A speech-output failure falls back to a text reply.

## WhatsApp

- `GET /whatsapp/webhook` answers Meta's verify handshake (`hub.verify_token` must match `WHATSAPP_VERIFY_TOKEN`). `POST /whatsapp/webhook` takes messages and delivery statuses signed with `X-Hub-Signature-256` (401 on a bad signature, 503 without `WHATSAPP_APP_SECRET`). Both are public: Meta calls them.
- Each message is handled once by its WhatsApp id (`whatsapp_inbound`), after the 200 goes back, by the first registered handler that matches the sender; the default replies "coming soon" when sending is set up. Senders are stored as phone hash plus last 4 digits only.
- Setup with a Meta test number, a tunnel for local testing, the 24-hour window and opt-in: [WHATSAPP.md](WHATSAPP.md).

## Cost, payback and salary

`GET /careers/{career_id}/cost` (student; optional `route_id`) answers, per route: cost, the student's scholarships, stipend, net cost, salary and payback month. `GET /careers/me` adds `costs`, a short summary (net cost range, payback month) for each card whose route has data.

- **Data:** `scripts/data/career_money.json`, kept apart from `careers.json`; types in `kaabil/shared/career_money.py`. Per route: fees, exam fees, materials (each a range, for the whole route, a year or a month), months of study, stipend while training, and where the student lives (`district` = daily bus to the district town, `city` = hostel, others cost nothing extra), course level and whether it is a technical course (for scholarships). Per path: monthly salary at the start and after 3 to 5 years. One assumptions table: bus fare per 6 km stage, kilometres to the district town, study days a month, hostel per month; and how many years each scheme pays. Every figure has a source (name and link), a checked date and `official` or `estimate`. A missing figure is left out and listed in `missing`, never guessed. Seed with `uv run --env-file .env python -m scripts.seed_career_money` after `seed_careers`; it fails on a career or route id the catalogue does not have.
- **Maths** (`kaabil/services/cost_math.py`, code only, unit-tested in `tests/test_cost_math.py`):
  - cost = fees + exams + materials + travel or hostel over the months of study
  - scholarships = schemes the student's latest Find money check found eligible that pay for the route's course level (the scheme's own `course_level` rule; AICTE Pragati only for technical courses), at the lowest amount the scheme names, times the years that apply (the scheme's limit or the route's length). "Not sure" or teacher-check schemes are listed as `need_checking` and not subtracted; a scheme paying a share of fees is `not_counted`.
  - net cost = cost - scholarships - stipend, never below 0; `net_low` pairs the lowest cost with the most money in, `net_high` the highest with the least. The raw parts are returned too.
  - payback = the first month after starting work when pay since then covers `net_high`, at the low and the typical (midpoint) starting pay, with no pay rises; `null` when not within 10 years.
- A path with no data answers 200 with `available: false` and a message; an unknown career or route is 404.
- The data was drafted from public pages on 2026-11-27 and needs a person to check it before a pilot.

## Near me (map)

PLAN_NEXT 4.3 and 4.9. One light request feeds the app's **Near me** section; details load on tap.

- **Endpoint.** `GET /map?lat=&lon=&radius_km=40&career=` returns the centre, up to 150 pins (only what a pin and a list row need) and counts.
  - **Institutes** come from `places` (2dsphere `$geoNear`), with the ones that lead to a path in the student's plan first (`fits`).
  - **Mentors** are shown at the centre of the area they cover.
  - **Openings** are placed at their district centre (`approximate`).
  - No model calls; the test checks the payload and that the geo index exists.
- **Centre.**
  1. The device position (`lat`/`lon`), sent once the student allows location in the app (works on phones, in the browser and on Windows).
  2. Otherwise the student's district centre from `districts`, a gazetteer of Maharashtra's 36 district headquarters with old names as aliases.
  3. Otherwise a default.

  The app shows the district straight away and moves to the exact spot when the location arrives.
- **Gaon Missions.**
  - `mission_sites` ties a Village Mission to a real village: a GPS `point` and a `radius_m`, the distance within which its proof photo should be taken.
  - `/map` returns them as `kind=mission` pins (title in the student's language, village, pay, skill, `radius_m`). `counts.missions` is the number of sites within the radius.
  - 16 demo sites in Satara, Pune and Nashik villages, approximate until a person sets the exact spot.
  - The Proof Checker uses them: the photo's EXIF GPS, or the phone's location sent with the proof, is compared with the mission's nearest active site (`PlaceRepository.nearest_mission_site`). A site marked `approximate` (a village centre) counts anywhere within 1 km.
- **Place details.** `GET /places/{id}` gives an institute's courses and the paths it leads to, with the student's net cost and payback from the cost data (4.8) where it exists, plus where the details come from and a directions link.
- **Job counts.** `GET /jobs/counts` and `counts` in `/map`: jobs, internships and tasks from organisations' openings, mentors, institutes, open Village Missions. These come from Kaabil's own data only; government and apprenticeship portal counts wait until their terms are checked (PLAN_NEXT §9).
- **Plan my path link.** `GET /careers/me` adds `nearby` for each card: institutes near the student that lead to the path, the nearest one and its distance, and mentors and openings for it. Worked out by code from the same queries; the Career Agent and its graph are unchanged.
- **Data.**
  - `scripts/data/places.json`: 16 real institutes in Satara, Pune and Nashik. Locations are approximate and courses are the usual ones for the kind; each says which official listing to confirm it on (DGT/NCVT, AICTE, AISHE).
  - `scripts/data/districts.json`
  - `scripts/data/mission_sites.json`
  - Load all three with `python -m scripts.seed_places`.

## Mentors and cohorts

PLAN_NEXT 4.4. Organisations (NGOs, companies, CSR) give mentors; each mentor runs **cohorts**: a group of students on related paths with one group chat, one-to-one chats with the mentor, endorsements and referrals to the organisation's openings.

- **Demo build, open by design.**
  - The full phone number is kept on `users.phone` (saved at login and by the seeds). It is shown on mentor pages, cohort member lists, one-to-one chats and the mentor's student page, so people can tap **Call**.
  - Any signed-in user may look at cohorts and their members.
  - Cohort suggestions say why they were made (`why`: shared plan paths, district, language, distance).
  - Hiding numbers, consent and reporting are for a real pilot (PLAN_NEXT §9), not built now.
- **Finding a cohort.** `GET /cohorts?career=&lat=&lon=` scores every cohort in code: shared plan paths, same district, the student's language and the mentor's distance. No LLM.
  - Open cohorts take a student at once.
  - A closed cohort makes a request; the mentor accepts it with `POST /cohorts/{id}/members/{student}`.
- **Chats.**
  - `conversations` hold one group per cohort (the mentor and its members) and one direct chat per mentor-student pair.
  - Messages (`mentor_messages`) are translated once, when sent, into every language the chat's members use (Sarvam). Each reader gets their language with the original kept. If translation fails, the original is shown with `translated=false`.
  - A voice note is stored encrypted (`FileService`, `voice_note`) and written out as text with Sarvam speech to text. It plays back through `GET /conversations/{id}/audio/{message}`.
  - The app polls `GET /conversations/{id}/messages?after=<server_time>` while a chat is open (no push).
  - New messages, join requests, acceptances, endorsements and referrals become in-app notifications. There is one alert per unread stretch of a chat, not one per message. In a group, students are alerted when the mentor posts and the mentor when a student posts; students posting to each other raise no alert.
  - In an announce-only group, only the mentor posts; the mentor can pin a note.
- **Endorsements and referrals.**
  - `POST /endorsements` adds a vouched skill, shown next to the Kaabil Card as `endorsements` on `GET /profile/me` and the public card.
  - `POST /referrals` refers a student to an opening (`GET /openings`). The mentor or the student updates its status.
- **Deleting a profile** also removes the student's memberships, direct chats, their messages, endorsements and referrals.
- **Seeding the demo network** (`scripts/data/mentors.example.json`) adds:
  - 3 organisations
  - 4 mentors, each with a login and a cohort (Satara, Nashik, Pune)
  - 5 openings
  - 5 demo students placed in cohorts

  Mentors log in with their phone (`+91980002000x`) and the development code.
## Fill any form

English fillable PDF forms only, for the demo (decided 2026-11-28). Student endpoints:

- `POST /forms` uploads a blank form (PDF, at most 5 MB). `integrations/pdf_forms.py` (pypdf) reads every box: name, label (its tooltip, or the name made readable), type (text, tick box, radio group, list), options, page, required, length. A flat or scanned PDF, a photo, an encrypted or broken file is refused with a clear code (`form_not_fillable`, `pdf_unreadable`...).
- **Matching:** `integrations/agents/form_mapper.py` sends the model only the box labels, names, types and options, never the student's data, and gets a detail key per box (`DetailKey` in `kaabil/shared/forms.py`) or nothing. Code checks every answer (a real box, once; `when` only on a tick box). If the model is off or fails, a keyword matcher does it (`matched_by: keywords`).
- **Values** come from code: the account name, the profile's confirmed facts (district, gender, income...), details typed for earlier forms (`form_details`, typed ones win), and worked-out ones (first and last name, today's date, place). A radio group or list gets the form's own option for the value ("female" picks "F").
- `GET /forms/{id}` shows every box with its value and source, and `missing`: one question per detail still needed, in form order. `PATCH /forms/{id}` takes `answers` (checked and kept in a standard form, then saved for the next forms), `fields` (preview changes to single boxes; `null` undoes) and `document_ids`. `GET/PATCH /me/form-details` show and edit saved details. `POST /forms/hear` turns a spoken English answer into text to check.
- `POST /documents` (PDF, JPEG or PNG; a type and title), `GET /documents`, `GET /documents/{id}/file`, `DELETE /documents/{id}`: stored encrypted with the phase 1 file storage (`FILE_ENCRYPTION_KEY` needed), owner only.
- `POST /forms/{id}/fill` makes one PDF: the filled form (scripts, auto-run actions and XFA removed), the chosen documents as pages (an image becomes a page), and a checklist page (what is attached, boxes left blank, what to tick, sign). `GET /forms/{id}/pdf` downloads it.
- New collections `form_details`, `documents`, `forms`. Deleting the profile deletes them and every file of the student.
- **Demo limits:** Hindi and Marathi forms are not supported (pypdf does no text shaping); Aadhaar and bank numbers are stored like other details; any Aadhaar document is accepted.

## Reading the contract

- **Who may call an endpoint:** `x-roles` on each operation (`public` = no token). Others need `Authorization: Bearer <token>` from `POST /auth/verify`.
- **Errors:** always `{"error": {"code": "...", "message": "..."}}`; request validation errors use FastAPI's 422 shape.
- **One chat endpoint:** `POST /chat/turn` (flat multipart fields plus optional `audio`). Profile, Career (Plan my path) and Eligibility (Find money) are functional. An identical `message_id` retry returns the cached reply with `replayed=true`; changing its payload returns 409. The `stage` tells the app which screen to show.
- Ownership is checked before loading a checkpoint. MongoDB leases serialize concurrent messages. An unfinished message must be retried before a new answer. A failed model node resumes from saved progress; a completed graph is reused if reply delivery failed.
- Confirmation saves a profile and its Kaabil Card with `saved` status; no one is alerted. Distress stops the conversation and alerts the student's mentors once (in-app); replies do not claim a mentor was contacted.
- **Uploads:** chat audio and mission photos are multipart. Mission photo details go in the `meta` form field as JSON.

## Conventions

- Money is whole rupees (`int`). Cost and income are always ranges with a source and a date.
- Ids: user records use MongoDB ObjectIds as 24-character hex strings; catalog records use slugs (`central_sector_scholarship`).
- Amounts, dates and links come from MongoDB, never from an LLM. Agent output models have no fields for them.
- Scheme links must be official `https` `.gov.in` or `.nic.in` addresses (`OfficialUrl`).
- Unknown fields are rejected everywhere (`extra="forbid"`), so typos fail loudly.
- No response includes a phone number or phone hash.

## Commands

LangSmith traces graph, model and voice calls to `kabbil` / `local`; see [LANGSMITH.md](LANGSMITH.md)
for key configuration and a synthetic end-to-end trace check.

Run from `server/`. Needs [uv](https://docs.astral.sh/uv/); it installs Python 3.12 if missing.

```bash
uv sync                                        # create .venv with Python 3.12 and all packages
uv run ruff check . && uv run ruff format --check .   # lint
uv run mypy                                    # strict type check
docker compose up -d                           # local MongoDB with vector search (tests that need it skip when it is down)
uv run --env-file .env uvicorn kaabil.main:app --reload   # run the API: http://localhost:8000/docs
uv run --env-file .env python -m kaabil.worker          # background jobs (a second process; Ctrl+C stops it)
uv run --env-file .env python -m scripts.try_profile     # English console; no MongoDB needed
uv run --env-file .env python -m scripts.show_traces     # recent LangSmith traces (see LANGSMITH.md)
uv run pytest -q                               # tests (warnings are errors)
uv run --env-file .env python -m scripts.seed_users scripts/seed_users.example.json   # roles for test phones
uv run --env-file .env python -m scripts.seed_careers   # the 59-path career catalogue with vectors (needs the embeddings key)
uv run --env-file .env python -m scripts.seed_demo     # one demo login per role; student 9000000001 has everything filled (after careers, missions, mentors)
uv run python -m scripts.export_openapi        # regenerate openapi.json after changing an endpoint or schema
uv run python -m scripts.export_openapi --check   # CI: fails if openapi.json is stale
```

## Changing the contract

1. Change the DTO in `kaabil/dto/` (or a shared type in `kaabil/shared/`) or the endpoint in `kaabil/controllers/`.
2. Run `uv run python -m scripts.export_openapi` and commit `openapi.json` with the change.
3. A new endpoint needs `openapi_extra=roles(...)`; tests fail without it.
4. Tell the people who use that part (see the table above).
