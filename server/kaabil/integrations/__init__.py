"""Outside systems the services call.

- sarvam.py: Sarvam AI speech to text, translation and text to speech (HTTP client only).
- llm.py: LangChain chat models, all through OpenRouter (one key; switch models by setting).
- agents/ and graph/: DRAFT contracts for the LangGraph agents, owned by the AI agents members.
  README.md is the guide to all agents; agents/<name>.md has each agent's notes.

Services call these; controllers never do.
"""
