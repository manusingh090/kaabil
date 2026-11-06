"""One LLM interface: complete_json(task, prompt, schema) -> dict. Groq by default, model from .env, cached by sha256(task + prompt)."""


def complete_json(task: str, prompt: str, schema: dict) -> dict:
    raise NotImplementedError("Workstream D, day 1")
