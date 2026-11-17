# Architecture

The full picture is in [KAABIL.md](KAABIL.md) (sections 3, 4 and 7). The profile flow is in [PROFILE_FLOW.md](PROFILE_FLOW.md).

## System

![System architecture](images/system_architecture.png)

- **One Flutter app** for students, teachers, partners and mentors. The login role decides the view.
- **Main backend (FastAPI + LangGraph):** checks the login token and role on every call, runs the agents, talks to MongoDB and the LLM.
- **Voice service (GPU):** speech to text (IndicConformer, Whisper for English), translation (IndicTrans2), text to speech (Indic-TTS, Parler-TTS for English). Only the main backend calls it.
- **MongoDB + vector search:** profiles, careers, schemes, missions, and the conversation state for each thread.
- **LLM:** Sarvam-105B, with Qwen3 as the backup.
- **Offline queue on the phone:** a message is saved when there is no network and sent when it returns.

## Agents

![Agents](images/agents.png)

- The **Guide** routes each student message to one of three workflows: Profile, Career or Eligibility.
- **Proof Checker, Connector, Teacher Helper and Data Updater** are called by the app or on a schedule.
- Agents only see simple English. Translation happens at the edges.
- Each agent has its own guardrails. Every agent's input is screened for prompt tricks (Granite Guardian), and personal details are hidden before storage (Presidio).
