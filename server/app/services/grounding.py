"""Grounded-only answers: every sentence must cite a retrieved record id, or it is dropped."""
from pydantic import BaseModel, Field

FALLBACK_LINE = {
    "hi": "Abhi pata nahi, apne teacher se poochhte hain.",
    "mr": "Abhi pata nahi, apne teacher se poochhte hain.",
    "en": "I don't know yet. Let's ask your teacher.",
}


class CitedSentence(BaseModel):
    text: str
    cites: list[str] = Field(default_factory=list)


class GroundedAnswer(BaseModel):
    sentences: list[CitedSentence] = Field(default_factory=list)


def ground(answer: GroundedAnswer, allowed_ids: set[str], lang: str = "hi") -> tuple[list[CitedSentence], bool]:
    """Keep sentences whose citations are non-empty and all retrieved. Returns (sentences, used_fallback)."""
    kept = [
        CitedSentence(text=s.text.strip(), cites=list(dict.fromkeys(s.cites)))
        for s in answer.sentences
        if s.text.strip() and s.cites and set(s.cites) <= allowed_ids
    ]
    if kept:
        return kept, False
    return [CitedSentence(text=FALLBACK_LINE.get(lang, FALLBACK_LINE["hi"]), cites=[])], True
