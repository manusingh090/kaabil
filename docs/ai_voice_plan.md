# AI + Voice plan (Hindi + English)

Status (2026-11-07): the server side is built (see `docs/server-design.md`).
- `ASR_PROVIDER` and `LLM_PROVIDER` work as described below.
- `POST /kahani/next` is implemented, with the backup question bank in `server/app/prompts/kahani_questions.json`.
- Not yet tested on real audio or a real local model. The phone side and the starter data are still to do.

## The idea in one line
The phone records audio and sends it to **our server**. The server turns the speech into text, thinks, decides, and sends **text** back. The phone shows the text and reads it aloud with its own voice.

## Who does what

| Part | Where it runs | What it does |
|---|---|---|
| **Phone app** | Student's phone | Records audio, saves it when offline, sends it to the server, shows results, reads replies aloud with the phone's own voice |
| **Our server** (FastAPI) | One machine we control | Receives audio, turns speech into text, runs the AI, runs the rules, stores data, sends text back |
| **Speech model** (Whisper) | **Inside our server** | Turns Hindi and English speech into text |
| **AI model** (skills, answers) | **Swappable**, not fixed yet | Reads text, picks skills, writes short answers |

## The flow

**When the phone is online:**
1. The student speaks, and the phone records it.
2. The phone sends the audio to our server.
3. The server turns the speech into text with Whisper.
4. The server's AI reads the text and finds skills or writes an answer.
5. The server's rules make the decisions, such as scholarship eligibility.
6. The server sends back text only.
7. The phone shows the text and reads it aloud with its own Hindi or English voice.

**When the phone is offline:**
1. The phone records and **saves the audio** on the phone. The red banner shows.
2. The phone can show a rough preview using its own offline speech-to-text. This step is optional.
3. Things that don't need the server keep working, such as scholarship rules and mission capture.
4. When the internet comes back, saved audio is sent automatically. The green banner shows, and the results appear.

**Special case: a classroom with no internet.**
Run the server on a laptop and connect the phones to the laptop's hotspot. Everything works with no internet at all.

## Speech-to-text (decided)
- **Tool:** `faster-whisper`, running inside our server.
- **Model:** `large-v3-turbo` for the best Hindi.
  - On a machine with a graphics card (GPU) it's fast: about a second or two per clip.
  - On a normal laptop processor it's slower; use `small` there if needed.
- **Languages:** Hindi and English, including mixed speech.
- **Backups:** Groq Whisper (online) or BHASHINI, only if our server is down or slow. They're off by default.
- **Setting:** `ASR_PROVIDER = local | groq | bhashini`.

## AI part (not fixed yet, so we make it swappable)
The server has **one AI function**. The rest of the code only calls that function, so changing the AI later means changing **one setting**, not the code.

| Option | Where | Good for |
|---|---|---|
| **Local model on a powerful machine**, via Ollama or vLLM | Our own GPU machine | No API keys, works without internet if the server is local, full control |
| **Groq** | Cloud | Quick to start, free tier, very fast |
| **Fake AI** | Built in | Automatic tests and practice without any machine or key |

- **Setting:** `LLM_PROVIDER = local | groq | fake`, plus `LLM_MODEL` for the model name.
- **Models to try on a powerful machine:** multilingual open models that handle Hindi, such as Qwen 2.5, Gemma or Llama 3.1 (7B–14B). Test a few with our sample stories and pick the best.

**Safety rules, whatever AI we use:**
- **Skills:** each skill must include the student's exact words as proof, or it's dropped.
- **Answers:** each sentence must come from our own data, such as careers, courses and schemes, or it's dropped.
- **Decisions:** eligibility always comes from the rules, never from the AI.

## Voice output (decided)
- The phone reads everything aloud with its **own built-in voice** (`flutter_tts`). This is free, works offline, and supports Hindi and English.
- Only the **very first welcome question** is a pre-recorded audio file. Everything after it is spoken by the phone's voice, because it changes for each student.

## Kahani questions adapt to each student
The next question depends on what the student just said. Example: the student says "मुझे मोबाइल ठीक करना देखना अच्छा लगता है" ("I like watching mobiles get fixed"). The next question becomes "मोबाइल में क्या ठीक होते देखा है?" ("What have you seen being fixed in a mobile?"), not a fixed question from a list.

**How it works (online):**
1. The student answers, and the audio goes to the server.
2. The server turns it into text and updates what it knows so far: skills, interests, class, and so on.
3. The server's AI writes the **next question**, based on what the student said and what is still missing. It always asks about one thing at a time.
4. The server sends the question as **text**.
5. The phone speaks it with its own voice.

**Rules for the question writer:**
- The question must be short, simple, and in the student's language (Hindi or English).
- It must aim at something we still need, from a checklist: interests, strengths, school subjects, family work, place, hopes. That way the story always covers what the Kaabil Card needs.
- It never asks for sensitive things like caste or income inside Kahani; those come only in Haq, with consent.
- After about 6–8 questions, or once the checklist is covered, it stops and builds the Kaabil Card.

**Offline (no server):**
- The phone keeps a small **backup question bank** in text: about 20 general but friendly questions, one or more per checklist topic.
- It picks the next unanswered topic and speaks that question with its own voice.
- Answers are saved as audio. When the internet returns, the server processes them and can ask 1–2 personal follow-up questions to fill gaps.

## Server settings (`infra/.env`)
```
ASR_PROVIDER=local          # local | groq | bhashini
ASR_MODEL=large-v3-turbo    # or small on weak machines
ASR_DEVICE=auto             # cuda (GPU) | cpu | auto

LLM_PROVIDER=fake           # local | groq | fake
LLM_MODEL=                  # e.g. a Qwen/Gemma/Llama model name
LLM_BASE_URL=               # address of the local AI server (Ollama/vLLM)
GROQ_API_KEY=               # only if LLM_PROVIDER or ASR_PROVIDER is groq
```

## Server endpoints involved
- `POST /speech/asr`: audio in, text out.
- `POST /kahani/next`: latest answer (audio or text) plus the conversation so far in; next question (text) and what we know so far out. This is a new endpoint that needs adding to the contract.
- `POST /profile/extract`: story text (or audio) in, Kaabil Card out (skills with quotes).
- `GET /careers/recommend`: 3 best careers plus 2 surprise ones, chosen by formula, not by AI.
- `POST /future-self/ask`: question in, answer grounded in our data out.
- `POST /plan`: chosen career in, 4-week plan out.

## Build order
1. **Speech-to-text inside the server:** `/speech/asr` with faster-whisper.
2. **The AI function**, with all three options (`fake`, `groq`, `local`), so we can start with `fake` and switch later.
3. **Starter data:** about 40 skills, about 15 careers and a few courses, as sample data the team can replace.
4. **Kahani:** adaptive next question (`/kahani/next`) plus the offline backup question bank, then the Kaabil Card.
5. **Career suggestions.**
6. **Future Self questions.**
7. **Phone side:** record, save offline, send, show, speak.

## Tests before building
1. **Speech speed and quality:** run faster-whisper on a few Hindi and English clips, on a laptop and on a GPU machine, and note the time and accuracy.
2. **AI model choice:** on a powerful machine, try 2–3 local models with the same sample stories and compare their Hindi and English quality.

## How we know it works
- Automatic tests run with the fake AI, so they need no keys or machines.
- Full check:
  1. Record a Hindi clip on the phone and send it.
  2. The server should return the correct text.
  3. The text should become a Kaabil Card with real quotes.
  4. That should give 3 careers plus 2 surprise options.
  5. An answer to a question should be read aloud by the phone.
- Offline check: send in airplane mode, see the red banner, turn the internet back on, see the green banner and the result.
