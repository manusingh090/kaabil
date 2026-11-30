# Architecture

The full picture is in [KAABIL.md](KAABIL.md). The images are from the Round 2 deck. The implemented Guide/Profile flow and current runtime setup are in [PROFILE_FLOW.md](PROFILE_FLOW.md) and [server/LANGGRAPH.md](../server/LANGGRAPH.md).

## The app today

![App screens](images/app_screens.png)

Home in Hindi, the Kaabil Card with Proofs of Skill, Near me in Marathi, a mentor signing a mission with the Proof Checker, and a mentor's students, from the app (`app/lib/main_profile.dart`) with the `seed_demo` and `seed_showcase` data.

## System

![System architecture](images/system_architecture.png)

- **One Flutter app** for students, mentors and employers (the mentor view replaced the teacher view on 2026-11-28). The login role decides the view.
- **Main backend (FastAPI + LangGraph):** checks the login token and role on every call, runs the agents, talks to MongoDB and the LLM.
- **Voice inside FastAPI:** the existing Sarvam API client handles speech and translation when configured. OpenRouter translates typed Hindi/Marathi when Sarvam is absent.
- **MongoDB + vector search:** profiles, careers, schemes, missions, and the conversation state for each thread.
- **Models through OpenRouter:** Perplexity Decider Flash for Guide decisions, Nemotron 3.5 Super VL for Profile, and configurable Qwen3 fallback.
- **Offline queue on the phone:** a message is saved when there is no network and sent when it returns.

## Agents

![Agents](images/agents.png)

- The **Guide** routes each student message to one of three workflows: Profile, Career or Eligibility.
- **Proof Checker, Connector, Teacher Helper and Data Updater** are planned for app/scheduled calls; their output contracts are present.
- Agents only see simple English. Translation happens at the edges.
- Profile uses structured output, quote checks, bounded questions and confirmation before saving. General Granite Guardian and Presidio integrations remain planned; the current prototype uses basic deterministic redactions.
