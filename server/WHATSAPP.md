# WhatsApp (Meta WhatsApp Business Cloud API)

Kaabil talks to parents and local employers on WhatsApp (see `docs/PLAN_NEXT.md` 4.2 and 4.7). This
file covers the plumbing: the client, the webhook and how to set them up. The parent bot and the
local jobs bot come in later phases and plug into the webhook as handlers.

## What is built

| Piece | Where | What |
|---|---|---|
| Client | `kaabil/integrations/whatsapp.py` | `send_text`, `send_template`, `send_buttons` (max 3, titles 20 characters), `send_list` (max 10 rows, row titles 24, descriptions 72), `send_audio` (upload, then send by media id), `download_media`. Limits are checked before anything is sent. `WhatsAppSender` is the protocol other services use |
| Webhook | `kaabil/controllers/whatsapp.py` | `GET /whatsapp/webhook` (Meta's verify handshake) and `POST /whatsapp/webhook` (messages and delivery statuses). Both public: Meta calls them, not the app |
| Logic | `kaabil/services/whatsapp_service.py` | Signature check, one handling per message id, statuses, routing to handlers |
| Data | `whatsapp_inbound`, `whatsapp_statuses` | Sender as phone hash plus last 4 digits; never the full number or the message text |

## Set up a Meta app and a test number

1. Go to https://developers.facebook.com/apps, create an app of type **Business**, and add the
   **WhatsApp** product. Meta gives you a free **test phone number** and a temporary access token
   (24 hours). For longer use, make a **system user** in Business Settings and give it a permanent
   token with `whatsapp_business_messaging` and `whatsapp_business_management`.
2. In WhatsApp, API Setup: copy the **Phone number ID** (not the phone number itself).
3. Add up to 5 recipient numbers you own under "To" and confirm each with the code Meta sends. The
   test number can only message these.
4. App settings, Basic: copy the **App secret**.
5. Pick any long random string as the **verify token** (`python -c "import secrets; print(secrets.token_urlsafe(32))"`).

## Settings (`server/.env`)

| Setting | What |
|---|---|
| `WHATSAPP_TOKEN` | Access token (bearer). Sending is off without it |
| `WHATSAPP_PHONE_NUMBER_ID` | The id of Kaabil's WhatsApp number. Webhook changes for other numbers are ignored |
| `WHATSAPP_APP_SECRET` | Checks `X-Hub-Signature-256`. The webhook answers 503 without it. Required with a token when `ENV=prod` |
| `WHATSAPP_VERIFY_TOKEN` | Your string for Meta's handshake. The GET answers 403 without it |
| `WHATSAPP_API_VERSION` | Graph API version, default `v23.0` |
| `WHATSAPP_TIMEOUT_S` | Per request, default 15 |

Unset means off: the server starts, the webhook refuses, nothing is sent.

## Webhook URL for local testing

Meta needs a public `https` URL. Run the API, then a tunnel to it:

```bash
uv run --env-file .env uvicorn kaabil.main:app --reload
cloudflared tunnel --url http://localhost:8000        # or: ngrok http 8000
```

In the app's WhatsApp, Configuration: Callback URL `https://<tunnel>/whatsapp/webhook`, Verify token
the same as `WHATSAPP_VERIFY_TOKEN`, then **Verify and save**. Subscribe to the `messages` field.
Send "hi" from one of your recipient numbers: the server replies "Kaabil on WhatsApp is coming soon"
and records the message in `whatsapp_inbound`. The tunnel URL changes each time; save it again in Meta.

## How a message is handled

1. Meta POSTs the event. The server checks the HMAC-SHA256 of the raw body with the app secret
   (constant-time compare; 401 on mismatch).
2. Delivery statuses (sent, delivered, read, failed) are stored once per message and status.
3. Each message is stored once by its WhatsApp id. Meta retries until it gets 200, so a repeat is
   answered 200 and skipped.
4. The server answers 200 at once. Then each new message goes to the first handler whose `match`
   says yes; the default handler (coming soon) is last. A failing handler is recorded as `failed`
   with the error type; Meta still got its 200.

Register a bot (later phases), for example at startup:

```python
whatsapp_service.register(ParentBot(...))     # match: phone hash is a registered, opted-in parent
whatsapp_service.register(LocalJobsBot(...))  # match: anyone else
```

`Sender.phone_hash` is the same keyed hash as `users.phone_hash`, so a sender can be matched to a
registered phone without storing the number. `Sender.phone` (E.164) is in memory only, for replying.

## WhatsApp's rules that shape the bots

- **24-hour window:** free-form messages (text, buttons, lists, audio) may be sent only within 24 hours
  of the person's last message to Kaabil. Outside it, only an **approved template** may be sent
  (`send_template`); Meta answers error 131047, which the client raises as `WhatsAppWindowClosed`.
  The weekly parent summary and deadline alerts therefore need approved templates (made in WhatsApp
  Manager, approval takes minutes to a day).
- **Opt-in:** a business may message someone only after they agreed to get messages from it. The
  parent flow sends nothing until the parent sends "JOIN" with a code, and STOP ends everything.
- **Audio:** WhatsApp accepts OGG/Opus, MP3, AAC, AMR and MP4 audio, not WAV. Sarvam's speech is WAV,
  so the parent bot must convert it (to OGG/Opus, which shows as a voice note) before `send_audio`.
- **Limits:** reply buttons 1 to 3 with titles up to 20 characters; lists up to 10 rows, row titles
  24, descriptions 72, the list button 20. The client refuses anything longer before calling Meta.

## Privacy

- Never stored: the full phone number, message text, captions, locations. The handler that owns a
  conversation decides what it keeps, under its own rules.
- Logs show only the last 4 digits (`mask_phone`). Meta's error messages are not copied into ours,
  since they can repeat the number. The token and app secret are hidden from `repr`.
- Media links from Meta are fetched only on Meta's hosts, so the token is never sent elsewhere, and
  downloads are limited to 16 MB and checked against Meta's SHA-256.

## Known gaps

- A message whose handler fails stays `failed`; nothing retries it yet, and the number needed to reply
  is not stored. The worker from phase 1 can pick up `failed` rows once a bot can act without the number.
- The default handler answers every message, so someone who sends five messages gets five replies.
