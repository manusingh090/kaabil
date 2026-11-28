# Kaabil app (students and mentors)

## Profile app (current, minimal)

The app for what the new backend supports today: log in, "Know me", the saved profile and the Kaabil Card. It starts from its own entry file; the rest of this README describes the earlier PoC app (`lib/main.dart`), which is kept but talks to the old server.

| Screen | File | What it does | API |
|---|---|---|---|
| Login | `lib/profile/screens/login_screen.dart` | Pick हिंदी / मराठी / English, phone, code `1234` (prototype) | `POST /auth/verify` |
| Home | `home_screen.dart` | Greeting, language switch, a blue card with the main action ("Know me", then the Kaabil Card, ready to share), tiles for Know me / My profile, Plan my path, Find money, Near me, Mentors, Learn from mentors (modules), Village Missions and Fill a form (both ask for Know me first and open the saved result if there is one) | `GET /profile/me`, `GET /careers/me` |
| Plan my path | `know_me_screen.dart` (`workflow: 'career'`) | The same chat: Kaabil asks only what it still needs (stream, age, how far the student can go), reads it back, then "See my paths" | `POST /chat/turn` with `button=career` |
| Plan my path results | `career_screens.dart` | Tabs "Best fits" and "More to explore" (when both exist), a row of small path cards to pick from, then the chosen path: headline, three numbers (training, cost range, first pay marked official or estimate), route with status and where, first steps as a timeline ending at the goal; "Why it fits you" and "Watch out" fold open on a tap; Interested / Not for me / All details; ruled-out paths and why; New plan | `GET /careers/me`, `POST /careers/me/feedback` |
| Path details | `career_screens.dart` | Every route with this student's status (now, after current class, after one step, not open now) and why, what you study, what you can become, pay, free learning, official links and sources | `GET /careers/{id}` |
| Find money | `know_me_screen.dart` (`workflow: 'eligibility'`) | The same chat: consent for private details (Yes / No), one short question per turn with tap answers (`choices`, sent back as `choice`; number questions also take voice or typing, all with Skip), read-back with Yes / Change (Change asks again), then "See my scholarships" | `POST /chat/turn` with `button=eligibility` |
| Find money results | `money_screens.dart` | Counts (eligible / maybe / not now), then a short card per open scheme: status, amount, what is not known yet, two documents, deadline, teacher-check note, Apply (official link to copy) and "Why?" opening the rule checklist (met / not met / not known). Schemes not open are folded into one row that opens to the rule that stops each. Check again | `GET /eligibility/me` |
| Scheme details | `money_screens.dart` | The rule checklist (not met first); tap a rule for its reason and the official clause word for word; amounts, documents, official apply link | from the check |
| Know me | `know_me_screen.dart` | Starts with what and where the student studies (not counted in the 5). A chat: Kaabil's questions with "Listen again", the student's answers, progress, big mic or "Type instead", Yes / Change at the read-back, then the card. A failed send keeps the answer and retries with the same message id | `POST /chat/turn` |
| My profile | `profile_screen.dart` | My studies (class or course and place), the five fields; edit; delete with a warning | `PATCH`, `DELETE /profile/me` |
| My studies | `studies_screen.dart` | Level (school, ITI, diploma, graduation, post-graduation), class or course and year, district, state | `PUT /profile/me/studies` |
| Kaabil Card | `card_screen.dart` | Blue card in the chosen language (asked with `?lang=`; English if translation is unavailable): class or course and place under the name, strengths, interests, goals, proud moment, QR with the Kaabil ID (no "verified" mark: no one checks the card since 2026-11-28); copy the share link | `GET /cards/{code}` link |
| Mentor home | `mentor_screens.dart` (`MentorHomeScreen`) | For a mentor phone (it replaced the teacher view on 2026-11-28): bell, Missions to sign (with the count), Jobs, My modules, then the mentor's groups and one-to-one chats. A student page has Call, Message, Vouch for a skill and Refer to a job | `/mentor/missions`, `/cohorts/mine`, `/conversations`, `/mentor/students/{id}` |
| My students (mentor) | `mentor_screens.dart` (`MenteesScreen`) | Every student under the mentor: group members in the order they joined, then one-to-one chats; each with studies and place, the group, tags (photo to sign, card made or not, Proofs of Skill, vouched, referred) and Call; search when there are more than 5; a tap opens the student page | `/mentor/mentees` |
| Jobs (mentor) | `mentor_screens.dart` (`MentorJobsScreen`) | One list of organisations' openings and local jobs from WhatsApp, the mentor's paths and district first, with how many mentees were referred; Refer a mentee picks one or more mentees and adds a note | `/mentor/jobs`, `/mentor/mentees`, `POST /referrals` |
| My modules (mentor) | `module_screens.dart` (`MentorModulesScreen`, `ModuleEditorScreen`) | Earnings (the mentor keeps 80%; demo: not paid out), each module with price, lessons, sales and an On sale switch, the sales list; New module: title, what it teaches, price (₹0 to ₹5000), lessons with an optional link | `/mentor/modules`, `PATCH /mentor/modules/{id}` |
| Learn from mentors | `module_screens.dart` (`ModulesScreen`, `ModuleScreen`) | Students: modules for their plan's paths first; a module shows its lessons locked until bought (free ones open at once); Buy asks to confirm and says no money is taken in the demo | `/modules`, `/modules/{id}`, `/modules/{id}/buy` |
| Village Missions | `mission_screens.dart` | List with what the student earned (and what is kept for a guardian under 18), the student's missions then open ones; a mission with why it matters, steps, where the ₹100 goes (₹70 / ₹10 / ₹20), "I'll do it", then "Take the photo" or "Choose a photo"; status and the mentor's note when a new photo is needed; a student in no mentor group is sent to Mentors first | `/missions`, `/missions/{id}/accept`, `/missions/{id}/proof` |
| Missions to sign (mentor) | `mission_screens.dart` (`MissionSignScreen`) | From the mentor home: the photo, the reasons to look closely, the Proof Checker's advice (shows the task? taken after accepting? location), Approve and sign, or Ask for a new photo with a note. The Kaabil Card then shows the Proof of Skill | `/mentor/missions`, `/missions/tasks/{id}/photo`, `/mentor/missions/{id}/decide` |

The look follows the team's "Kaabil UI Concepts" design (Home, Kahani, Kaabil Card, CareerGPS, Haq and Teacher boards): cream background, blue and saffron, labels in the student's language with English underneath. Shared pieces are in `lib/profile/ui.dart`; colours and fonts come from `lib/app/theme.dart`. Screen names follow `docs/KAABIL.md` (Know me, Plan my path, Find money), not the design's older names.

Run it (server first: `docker compose up -d` and `uv run --env-file .env uvicorn kaabil.main:app --reload` in `server/`; chat needs `OPENROUTER_API_KEY`, voice needs `SARVAM_API_KEY`):

```bash
cd app && flutter pub get
flutter run -d chrome -t lib/main_profile.dart --dart-define=KAABIL_API=http://localhost:8000
flutter analyze && flutter test
```

In Chrome, allow the microphone when asked. On an Android emulator the default server is `http://10.0.2.2:8000`; on a real phone pass your computer's address in `KAABIL_API`.

## Earlier PoC app

The Flutter app for **students** and their **teachers**. It's voice-first and bilingual (Hindi first, English second), and it works offline. Partners use `partner_web` instead.

Built from the "Kaabil UI Concepts" design (8 screens). The design rules it follows:
- Every screen has a mic or a Listen button.
- Labels are bilingual.
- Each screen has one main action, and touch targets are at least 44 px.
- Status always pairs an icon with a word, never colour alone.
- "Saved on phone" makes offline visible.

## Screens

| Screen | Route | What it does | API |
|---|---|---|---|
| Login | `/login` | Phone number and OTP. A new phone makes a student account, or a teacher account with the switch on. Partner accounts are refused. | `/auth/otp`, `/auth/verify` |
| Welcome | `/welcome` | First run: name, class, date of birth, district, and consent (app use, voice, and the guardian's consent for under-18s). | `PATCH /auth/me`, `PUT /profile/me`, `POST /consent` |
| Home | `/` | Greeting and the "ask by speaking" mic, which transcribes the question and opens the right screen. The three main tiles, a badge for open schemes, the newest mission, and the "saved on phone" line. | `/speech/asr`, `/missions`, `/eligibility/check` |
| Kahani | `/kahani` | Spoken story: the server picks each question and the phone speaks it. The student answers by voice or by typing, and progress shows as n / 8. The unfinished conversation is kept on the phone. When it ends, the answers become the profile. | `/kahani/next`, `/profile/extract`, `/skills` |
| Kaabil Card | `/card` | Name, class, strengths (tap one to see the student's own words, or remove it), top career fits, and a QR for a verified skill. Share on WhatsApp, or listen to the card. | `/profile/me`, `/careers/recommend`, `/me/credentials` |
| Career GPS | `/path` | Two tabs: 3 best fits and 2 wildcards. For each career: training time, cost and first pay, with a source link. A week-by-week plan with tasks the student ticks off, and "ask your future self". | `/careers/recommend`, `/careers/{id}`, `/plan`, `/plan/me`, `/future-self/ask` |
| Haq | `/money` | Counts of eligible, maybe and not-now schemes. Eligible cards show papers, deadline, Apply and Why. A "maybe" card asks the rules engine's single `ask_fact` question (tap, type or speak); the answer re-runs the rules and is saved to the profile. | `/eligibility/check`, `/applications`, sync `profile.facts_updated` |
| Gaon Missions | `/missions` | Near me, this week, and my missions. The earnings chip opens the Wallet. A 4-step status bar: taken, done, teacher check, paid. | `/missions`, `/me/attempts`, `/wallet` |
| Mission | `/missions/:id` | The steps, then proof (photos, a voice note, a few words) sent through the outbox. | `/uploads/sign`, `/missions/{id}/attempts` |
| Wallet | `/wallet` | Total earned. Under 18, earnings are learning credits; adults can withdraw to UPI. Recent payments, and credentials with a QR to verify. | `/wallet`, `/wallet/payout`, `/me/credentials` |
| Teacher mode | `/teacher` | Approve, or send back with a note. Each decision has a 5-second undo, then goes through the outbox. Shows evidence photos and the class list. | `/attempts/pending`, `/attempts/{id}/approve`, `/teacher/class`, `/uploads/object` |
| Settings | `/settings` | Language, items waiting on the phone (sync now, or remove failed ones), a demo switch that turns the network off, the server address, and sign out. | |

## Offline

- **Reads:** `OfflineClient` (`lib/platform/db/`) keeps the last good answer to every GET, and to `POST /eligibility/check`, on the phone. With no network the saved copy comes back, so every screen still opens. Request results drive the red (offline) and green (back online) banners.
- **Writes:** these go through the outbox (`lib/platform/sync/outbox.dart`): mission proof (photos and audio are uploaded first), profile answers, scheme applications and teacher decisions.
  - Each job has a client UUID, so a retry is never applied twice.
  - The outbox is sent on reconnect, at sign-in, and with "Sync now".
- **Sign-out** clears saved answers and the outbox from the phone.

## Run it

```bash
# API with demo data (from server/)
python -m scripts.demo_reset --beat 7
uvicorn app.main:app --port 8000

# App (from app/): browser, emulator or phone
flutter run -d chrome --dart-define=KAABIL_API=http://localhost:8000
flutter run --dart-define=KAABIL_API=http://<your-pc-ip>:8000
```

The Android emulator reaches your PC at `10.0.2.2:8000`, which is the default on Android. The login page shows the server address and lets you change it.

Demo sign-in, with OTP `123456`:
- Pooja (student, Class 10): `+91 90000 00001`
- Her teacher: `+91 90001 00001`

Voice needs the server's speech-to-text (`pip install -e "server[asr]"`). Without it, the app offers typing instead.

## Code map

- `lib/app/`:
  - `state.dart`: AppState (user, language, network, outbox, on-phone memory), `AppScope`, and `context.app`.
  - `router.dart`: auth, welcome and teacher redirects, plus the bottom-bar shell.
  - `theme.dart`: design tokens in `K`.
- `lib/ui/widgets.dart`: shared widgets:
  - `RoundButton`, `ListenButton`, `MicButton`, `Waveform`.
  - `KCard`, `Pill`, `StatusTag`, `StageBar`.
  - `NetworkBanner`, `SavedOnPhone`, `KBottomBar`.
  - `Loader`, `EmptyState`.
- `lib/features/`:
  - `auth/`: login, welcome, settings.
  - `discover/`: home, Kahani, Kaabil Card, voice intent.
  - `future_self/`: Career GPS, future self.
  - `haq/`: schemes, fact questions.
  - `missions/`.
  - `wallet/`.
  - `teacher/`.
- `lib/platform/`:
  - `voice/`: recorder (`record`) and speaker (`flutter_tts`).
  - `sync/`: the outbox.
  - `db/`: the offline HTTP cache.
- The API client and models are in `packages/kaabil_core` (`KaabilApi`; student models in `student.dart`).

## Not built yet

- Vosk on-device speech recognition.
- Drift/SQLCipher storage. Today the cache and outbox use `shared_preferences`.
- The hotspot hub.
- The content pack for offline Kahani.
- Openings (listings), teacher modules and mentor threads.
