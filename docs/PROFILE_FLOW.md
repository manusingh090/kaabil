# Kaabil: profile building flow

How a student builds their profile by voice: the app screens, how a message travels, how the LangGraph Guide (Perplexity Decider Flash) and the Profile Agent work, and what is saved between turns.

The Guide + Profile flow is implemented in `server/`; see [LANGGRAPH.md](../server/LANGGRAPH.md) for setup and exact behavior. `server/openapi.json` is the API contract. Career and Eligibility return explicit unavailable responses. Remaining app screens, evaluations and later agents are still planned.

---

## 1. The pieces

```mermaid
flowchart LR
    subgraph Phone
        APP["Flutter app<br/>student view"]
        Q[("Offline queue")]
    end
    subgraph Backend["Main backend (FastAPI)"]
        API["Chat handler"]
        subgraph LG["LangGraph"]
            G["Guide node<br/>Decider Flash"]
            P["Profile Agent node<br/>LLM"]
            C["Career (stub)"]
            E["Eligibility (stub)"]
        end
        CP[("Checkpointer<br/>MongoDB, by thread_id")]
        V["Sarvam voice inside backend<br/>speech to text, translation, speech"]
    end
    D["OpenRouter Decisions API<br/>pplx-decider-flash"]

    APP <--> Q
    Q -- "answer (when online)" --> API
    API -- "reply" --> APP
    API <--> V
    API --> G
    G <--> D
    G --> P
    G --> C
    G --> E
    API <-- "load / save state" --> CP
```

- The **app** only talks to the main backend.
- Voice runs inside the backend through Sarvam. Without a Sarvam key, OpenRouter translates typed Hindi/Marathi at the edges. Model prompts see **English only**.
- The **Guide** decides; the **Profile Agent** writes text; **code** applies the rules.
- The **checkpointer** saves the conversation state after every turn and loads it on the next one.

---

## 2. App screens (wireframe)

```
+------------------+   +------------------+   +------------------+
|  Choose language |   |  Kaabil          |   |  Know me   2 / 5 |
|                  |   |                  |   |  ####......      |
|  [ Marathi ]     |-->|  [ Know me     ] |-->|                  |
|  [ Hindi   ]     |   |  [ Plan my path] |   |  "What would you |
|  [ English ]     |   |  [ Find money  ] |   |   like to do in  |
|                  |   |                  |   |   future?" (play)|
+------------------+   +------------------+   |                  |
                                              |  ( hold mic to   |
                                              |     speak )      |
                                              +--------+---------+
                                                       | answer sent
                                                       v
+------------------+   +------------------+   +------------------+
|  Profile saved   |   |  Is this right?  |   |  Thinking...     |
|                  |   |                  |   |                  |
|  Kaabil Card     |<--|  "You help on    |<--|  (offline: "Saved|
|  waiting for     |yes|   the farm, fix  |   |   - will send    |
|  teacher check   |   |   phones, want   |   |   when online")  |
|                  |   |   computers..."  |   +------------------+
|  [ Home ]        |   |                  |     ^ loops back to the
+------------------+   | [ Yes ] [Change] |     | question screen until
                       +------------------+     | the profile is complete
```

Screen states the app needs to handle (from the `stage` in each reply):

| Stage in reply | Screen |
|---|---|
| `interview` | Question screen: text, play audio, progress, mic |
| (waiting) | Thinking screen; if offline, "saved, will send when online" |
| `readback` | Summary with **Yes** / **Change** (student can also answer by voice) |
| `saved` | Profile saved, waiting for teacher check |
| `alert` | A calm message asking the student to speak to a teacher or trusted adult, no more questions |

---

## 3. One turn, end to end

The question always comes back **as the response to the request that carried the answer**. The Profile Agent never pushes anything; it writes `reply` into the graph state, the graph ends, and the backend returns it.

```mermaid
sequenceDiagram
    autonumber
    actor S as Student
    participant A as App
    participant B as Backend
    participant V as Sarvam voice inside backend
    participant G as Guide node
    participant D as Decider Flash
    participant P as Profile Agent
    participant CP as Checkpointer

    S->>A: speaks the answer
    A->>B: answer audio + lang + thread_id + message_id
    Note over A: waits (Thinking…)
    B->>V: speech to text
    V-->>B: Hindi / Marathi text
    B->>V: translate to English
    V-->>B: English text
    B->>CP: load state for thread_id
    CP-->>B: stage, profile, covered, asked, last_question
    B->>G: run graph with the message
    G->>D: state + questions (distress, clear, 5 fields)
    D-->>G: probabilities
    G->>P: route to Profile (active agent)
    Note over P: LLM extracts details,<br/>picks next missing field
    P-->>B: reply = next question (English)
    B->>CP: save updated state
    B->>V: translate reply + text to speech
    V-->>B: reply in student's language + audio
    B-->>A: HTTP response: reply, audio, stage, progress
    A->>S: shows and plays the question, opens mic
```

The first question works the same way: tapping **Know me** sends a "start" request with no answer, and the Profile Agent's opening question comes back in the response.

---

## 4. The LangGraph graph

The graph runs **once per student message** (not `interrupt()`), so every message passes through the Guide. The checkpointer carries the state between runs and saves intermediate steps. Empty button/control turns skip the Decider call; message turns use the Decisions API at `/api/alpha/decisions`.

```mermaid
flowchart TD
    START((START)) --> G["Guide node<br/>one Decider call"]
    G -->|distress| AT["Alert teacher"]
    G -->|active agent = profile,<br/>or route = profile,<br/>or Know me button| P["Profile Agent"]
    G -->|route = career| C["Career (stub)"]
    G -->|route = eligibility| E["Eligibility (stub)"]
    G -->|unclear| ASK["Ask student<br/>show 3 buttons"]
    P --> END((END))
    C --> END
    E --> END
    AT --> END
    ASK --> END
```

**Routing order in code:**
1. Distress above 0.7 → Alert teacher
2. An agent is already active (e.g. profile in progress) → stay with it
3. Button tapped → that agent
4. Route confident (above 0.6) and not "other" → that agent
5. Otherwise → ask the student

**Decider questions per turn** (one call, answered in parallel):

| Key | Type | When asked | Meaning |
|---|---|---|---|
| `distress` | noul | always | Student sounds upset, unsafe or in crisis |
| `route` | choice | always | profile / career / eligibility / other |
| `clear_answer` | noul | profile interview | Clear reply to the question with real detail |
| `has_daily_life` | noul | profile interview | Describes daily life or routine |
| `has_interests` | noul | profile interview | Says what they enjoy |
| `has_skills` | noul | profile interview | Shows something they can do |
| `has_goals` | noul | profile interview | Says what they want to become or achieve |
| `has_proud_moment` | noul | profile interview | Describes something they did well |
| `agrees` | noul | profile read-back | Agrees the summary is correct |

If the Decider fails, refuses or a key is missing, keep the judgment as `None` (not answered). During an active interview, the Profile Agent can still extract supported facts. An unanswered agreement never confirms a profile.

Thresholds (0.7, 0.6) are starting guesses; tune them on real answers.

---

## 5. Inside the Profile Agent

```mermaid
flowchart TD
    K["Know me tapped"] --> Q1["Ask opening question"]
    Q1 --> ANS[/"Student answers"/]
    ANS --> CL{"Clear answer?"}
    CL -- "no, first time" --> RE["Ask again, simpler"]
    RE --> ANS
    CL -- "no, already re-asked" --> SKIP["Leave topic unanswered"]
    CL -- "yes, or not answered" --> FILL["LLM proposes quoted profile fields"]
    FILL --> EN{"All topics answered or skipped,<br/>or 5 questions asked?"}
    SKIP --> EN
    EN -- no --> NX["Ask about first missing field"]
    NX --> ANS
    EN -- yes --> RB["Read-back: Is this right?"]
    RB --> AG{"Student agrees?"}
    AG -- no --> FIX["LLM applies the change"]
    FIX --> RB
    AG -- yes --> SV["Save profile + Kaabil Card<br/>waiting for teacher check"]
```

**Studies first:** before the five questions, Kaabil asks which class or course the student is in and in which district and state. It is not counted in the 5, is re-asked once at most, and is saved as confirmed facts (shown on the card, editable on the profile).

**Profile fields:** `daily_life`, `interests`, `skills`, `goals`, `proud_moment`. One answer can fill several.

**Rules:**
- Re-ask an unclear question **once**; if still unclear, move on (don't get stuck).
- Maximum **5 questions** (re-asks don't count).
- Code chooses the first missing topic, excluding topics skipped after a re-ask. It accepts an LLM question about that topic when valid, otherwise uses a fixed question. A later supported answer removes the topic from the skipped list.
- Read-back is in the student's language; Yes/Change buttons or a spoken answer both work.
- Never ask personal or sensitive details. Record strengths and interests only, no labels.

**Who does what:**

| Part | Job |
|---|---|
| Decider (Guide) | Judges: distress, clear, fields covered, agrees |
| LLM (Profile Agent) | Extracts quoted details, drafts the next question, proposes explicit corrections |
| Code | Thresholds, re-ask once, max 5, next missing topic, grounded updates, canonical read-back and saving |

---

## 6. State saved by the checkpointer

One saved state per conversation (`thread_id`). Draft fields:

| Field | Example | Notes |
|---|---|---|
| `message` | "I help my father in the field…" | This turn's student message, English |
| `lang` | `hi` | For translating the reply |
| `active_agent` | `profile` | `None` when nothing is in progress |
| `stage` | `interview` | `interview` / `readback` / `saved` |
| `last_question` | "What would you like to do in future?" | Sent to the Decider with the answer |
| `decision` | `{distress: 0.02, clear_answer: 0.91, …}` | This turn's Decider answers |
| `profile` | `{skills: ["phone repair"], …}` | Filled by the LLM |
| `covered` | `["daily_life", "skills", "interests"]` | Fields done |
| `asked` | `2` | Questions asked so far |
| `retried` | `false` | Already re-asked this question? |
| `reply` | "What would you like…" | Goes back to the app |

- **Default, including development:** MongoDB checkpointer (`langgraph-checkpoint-mongodb`), so a student can stop today and continue tomorrow.
- **Temporary experiments:** `GRAPH_CHECKPOINTER=memory` (lost on restart; refused in production).

---

## 7. Example: Rahul

| # | Agent asks | Rahul says (English after translation) | Guide sees | Next |
|---|---|---|---|---|
| 1 | What do you do on a normal day? | I help my father in the field, fix phones for people, and enjoy electronics | clear · daily life, skills, interests | missing: goals, proud moment |
| 2 | You fix phones, nice! What would you like to do in future? | Umm… don't know | not clear | ask again, simpler |
| 2b | If you could have any job, what would it be? | Something with computers, maybe in an office | clear · goals | missing: proud moment |
| 3 | Tell me about something you did that made you proud | I fixed the school's speaker before the 15 August function | clear · proud moment, skills | all covered → read-back |
| — | "You help on the farm, repair phones and electronics, fixed the school speaker, and want to work with computers. Is this right?" | हाँ, सही है | agrees | save → teacher verifies |

---

## 8. Situations to handle

| Situation | What happens |
|---|---|
| Student closes the app halfway | State is saved under the `thread_id`; on return the agent repeats the last question |
| No network | Answer waits in the offline queue; the next question arrives in the response when it's sent |
| Queue sends the same answer twice | Backend sees the same `message_id` and returns the reply it already gave |
| Unclear speech | Re-ask once, simpler; then move on |
| Student sounds distressed | Stop questions, ask for a trusted adult, queue an alert when a class is linked |
| Decider down or refuses | Keep judgments unanswered; accept supported profile facts, never assume agreement |

---

## 9. Communication with the app

- **Answers go over HTTP**: one request per answer, the question comes back in the response. This fits the offline queue and retries.
- **Optional WebSocket** while the app is open, for live status ("Transcribing…", "Thinking…") or streaming text. If it drops, nothing is lost because the real reply comes over HTTP.
- **Push notifications** for things that happen while the app is closed (e.g. "Your teacher verified your profile").

---

## 10. Open for the team

- Exact endpoint names and the reply format
- WebSocket now or later
- Fixed offline question set (answer all 5 offline, Guide checks them together when online) vs live turn-by-turn
- Tuning the Decider thresholds on real student answers
- When to plug in Career and Eligibility
