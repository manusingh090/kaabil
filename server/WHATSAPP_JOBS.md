# WhatsApp voice notes for Village Missions

Each voice note creates one private vacancy for the registered shopkeeper. The employer can correct the draft and fill in missing fields in the Flutter app. **Confirm and publish** makes that exact version visible to students under **Village Missions → Available jobs**. Student interest is recorded once per account. The employer sees a count and can close the position.

## Run the demonstrated Vonage setup on another laptop

The shopkeeper sends a voice note to the Vonage WhatsApp sandbox. The team's Vercel inbox receives it over HTTPS. A worker inside the local FastAPI process collects it and saves a private draft in MongoDB. The public inbox for this demo is `https://kaabil-whatsapp-inbox.vercel.app`. Its access token and the full provider callback URL are private.

1. Clone the **whole repository** at the revision containing this feature. The app loads `../packages/kaabil_core` by relative path. Install Git, uv, FFmpeg (available as `ffmpeg` on PATH), Flutter stable and Chrome. The demo uses Python 3.12, Flutter 3.50.1 and MongoDB 8. Use Docker Compose for local MongoDB or supply a reachable MongoDB instance. The worker needs internet access to the inbox, the recording, Sarvam and OpenRouter.
2. From `server/`, run `uv sync --locked --python 3.12`. Run `docker compose up -d` if using the bundled database. Copy `.env.example` to `.env` (`Copy-Item .env.example .env` in PowerShell, `cp .env.example .env` on macOS/Linux). Set these entries in the private copy, replacing the placeholders:

   ```dotenv
   WHATSAPP_INBOX_URL=https://kaabil-whatsapp-inbox.vercel.app
   WHATSAPP_INBOX_TOKEN=<team inbox token>
   SARVAM_API_KEY=<speech API key>
   OPENROUTER_API_KEY=<model API key>
   MONGO_URL=mongodb://localhost:27017
   MONGO_DB=kaabil
   ```

   Get the inbox token from the person running the demo. It matches the relay's `KAABIL_INBOX_TOKEN`. This setup reuses the existing Vonage callback and Vercel deployment. Twilio credentials, a tunnel and the Vercel CLI are optional for other setups.
3. Register the employer **before starting the worker**. The shopkeeper's Indian mobile number must be joined to this Vonage sandbox. On a fresh database, save the following array to a UTF-8 file called `employer.json` in your home directory, replacing the example phone with the joined number. Keep that file outside Git.

   ```json
   [{"phone":"+919000400001","name":"Demo shop","role":"partner","partner_type":"employer"}]
   ```

   From `server/`, run `uv run --env-file .env python -m scripts.seed_users "$HOME/employer.json"`. Seed and run the API with the same database and phone salt.
4. When handing the demo to another laptop, finish processing outstanding drafts on the old worker, then stop it **before starting the new worker**. Both read the same queue. With separate databases, a callback goes to whichever worker collects it first. A fresh database starts with an empty feed. To keep existing accounts and listings, use the same reachable database (and `MONGO_DB` and `PHONE_SALT`) or restore the demo database on the new host.
5. From `server/`, start the API and worker. Keep this terminal running. Open `http://127.0.0.1:8000/health` and check for `{"status":"ok"}`.

   ```sh
   uv run --env-file .env uvicorn kaabil.main:app --host 127.0.0.1 --port 8000
   ```

6. In a second terminal, from `app/`, launch the employer/student app.

   ```sh
   flutter pub get
   flutter run -d chrome -t lib/main_profile.dart --dart-define=KAABIL_API=http://127.0.0.1:8000
   ```

7. Log in with the seeded employer number and select the recording language (Hindi, Marathi or English). Send a **fresh voice note of up to 30 seconds** to the joined Vonage chat. Include shop, village, role, openings, workdays, hours and pay with its period. The worker checks the inbox every 20 seconds. Allow time for transcription, then refresh **My vacancies**. Open **Review vacancy**, correct the details and tap **Confirm and publish**. With a separate student login, open **Village Missions → Available jobs** to see the listing.

For a group demo, point all app clients at one reachable backend to share a feed. A browser's `127.0.0.1` always points to its own laptop. The commands above bind the fixed-code prototype API to loopback for private testing. If a teammate already has private SSH access to the demo host, they can forward its API port to their own loopback and run only step 6 with that forwarded port.

### Setting up a separate Vonage sandbox inbox

Deploy only `whatsapp_webhook/` to a separate Vercel project with its own random `KAABIL_INBOX_TOKEN`. Its Vonage endpoint is `/webhooks/vonage/whatsapp?route=<callback token>`. Derive that write-only token with `sandboxRoute(KAABIL_INBOX_TOKEN)` from `whatsapp_webhook/api/vonage.js`. Set the full private URL as the sandbox **Inbound** HTTP POST webhook. The Status URL is optional. The worker currently accepts the sandbox destination +1 415 738 6102. Use the new project's HTTPS origin and inbox token in the worker. The queue retains each callback for up to 24 hours. The provider also controls how long the recording can be downloaded.

## Optional Twilio sandbox

The team's Twilio trial returned HTTP 403 on media downloads. The Vonage steps above are the working demo path.

1. Join the Twilio sandbox from the shopkeeper's WhatsApp phone. Use a separate Kaabil student login for viewing the listing.
2. From `server/`, run `uv sync --locked` and `docker compose up -d`. Install FFmpeg on the API worker's PATH and check `ffmpeg -version`. Copy `.env.example` to `.env` if you haven't set it up yet.
3. Set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `SARVAM_API_KEY`, and `OPENROUTER_API_KEY` in the ignored `.env`. Use the Twilio account that owns the sandbox. Keep the auth token on the server.
4. Register the pilot shopkeeper with the existing seed command. In a private JSON file **outside the repository**, put the following array and replace the example phone with the actual joined WhatsApp number.

   ```json
   [{"phone":"+919000400001","name":"Demo shop","role":"partner","partner_type":"employer"}]
   ```

   Run `uv run --env-file .env python -m scripts.seed_users <path-to-private-json>`. This assigns the employer role to that phone, including an existing account.

5. Start the webhook-only listener. For a local demo use an HTTPS tunnel to this port. For example, with Cloudflare Tunnel installed, run these in separate terminals:

   ```sh
   uv run --env-file .env uvicorn kaabil.main:create_webhook_app --factory --host 127.0.0.1 --port 8001
   cloudflared tunnel --url http://127.0.0.1:8001
   ```

   Set `TWILIO_WEBHOOK_URL` in `.env` to the tunnel's exact HTTPS URL followed by `/webhooks/twilio/whatsapp`. Restart the listener to load it. Port 8001 exposes only the signed webhook. Keep the prototype's fixed-code login on the local app port.

6. Start the API and its draft worker with `uv run --env-file .env uvicorn kaabil.main:app --port 8000`. In Twilio, select **Receive a message → Auto-reply settings → Custom**. Enter the same webhook URL, choose **POST** if prompted, and save. When the tunnel hostname changes, update both places and restart the two processes.
7. From `app/`, run `flutter pub get` and `flutter run -d chrome -t lib/main_profile.dart --dart-define=KAABIL_API=http://localhost:8000`. Choose the language you will record in (Hindi, Marathi or English) and log in with the seeded employer phone. Send a **fresh voice note of up to 30 seconds** to the sandbox and tap refresh on **My vacancies**. One voice note represents one vacancy. Earlier sandbox logs are not imported.

   For example, record “Gupta Kirana in Rampur needs one shop helper, Monday to Saturday, four to eight in the evening. The pay is six thousand rupees per month.” In the review screen, check that the amount is ₹6,000 and the period is “month.”

8. Open **Review vacancy**. Check the transcript, shop, village, role, workdays, hours, openings, amount and pay period. Correct any mistakes, fill in missing details, and tap **Confirm and publish**. The WhatsApp trial supports template sends; the interactive review runs in Kaabil.
9. Sign in as a student and open **Village Missions → Available jobs**. Tap **I'm interested**. Back in the employer account, the count updates on refresh. Tap **Position filled** to remove the vacancy from the feed.

### Using Twilio with the hosted inbox

The standalone project in `whatsapp_webhook/` runs on Vercel Hobby. Deploy **only that directory**. Its production variables are `TWILIO_ACCOUNT_SID`, a random `KAABIL_ROUTE` identifier and a separate random `KAABIL_INBOX_TOKEN`. The local server keeps the Twilio Auth Token, Sarvam key and OpenRouter key. The callback carries sender and media metadata. Vercel Queues retains each audio callback for up to 24 hours in `iad1`.

Set `TWILIO_WEBHOOK_URL` locally to the deployed production domain followed by `/webhooks/twilio/whatsapp?route=<KAABIL_ROUTE>`. Paste the **same full value** into Twilio's **Custom** inbound webhook field. Set local `TWILIO_INBOX_TOKEN` to the hosted project's `KAABIL_INBOX_TOKEN`. Start the private API with the employer's database and the updated environment. It checks the hosted inbox every 20 seconds, verifies Twilio's signature and acknowledges each event after durable intake. This mode works with the local API alone. The separate listener and tunnel in step 5 are only for direct delivery.

Test using a fresh recording. A past sandbox message in Twilio's logs does not populate the hosted inbox. If the signed callback lacks a usable media ID, the worker looks up the attachment in Twilio's Media list for that account and message. The private worker log records the link format and whether the identifiers match. If Twilio denies access, the draft displays the HTTP status. The employer can optionally attach their own copy on that draft. Open **Review vacancy** to check the extracted fields before publishing.

## If a draft is missing

- In Twilio Logs, check the delivery of the **new** callback. HTTP 403 points to an account/token or exact webhook URL mismatch. HTTP 503 means the server lacks a required Twilio setting.
- A joined phone must also be seeded as a Kaabil employer before recording. Text, non-audio attachments and unregistered senders are acknowledged without creating vacancies.
- For hosted Vonage intake, check the main API has both `WHATSAPP_INBOX_URL` and `WHATSAPP_INBOX_TOKEN`, and that the employer login is using its database. For direct Twilio intake, the listener and worker need the same MongoDB and `TWILIO_WEBHOOK_URL`. An expired processing lease is reclaimed after restart. If transcription or extraction fails, the owner sees an editable draft with an explanation.
- Only the employer can access the transcript. Once the employer publishes or discards the draft, the transcript is cleared. Student cards omit sender and media identifiers.

## Local verification

From `server/`, `uv run pytest -q tests/test_whatsapp_jobs.py` tests a signed callback, a retry, employer-only review, corrections, publication, interest and closing against a disposable database. Twilio media, Sarvam and OpenRouter calls are substituted for that test. The separate codec test uses real FFmpeg and Ogg/Opus.
