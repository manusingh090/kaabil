"""What each agent's LLM call must return (structured output). Code validates these before use.

DRAFT CONTRACT, owned by the AI agents members; change freely.

Guardrail shared by all of them: amounts, dates and links never come from the LLM. They come from
MongoDB, so none of these models has a field for them.
"""
