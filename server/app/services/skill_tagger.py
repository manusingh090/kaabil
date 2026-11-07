"""Offline skill tagger: dictionary match on the transcript (fallback when the LLM is unavailable).

Same idea as the on-device tagger in the app, so offline and server profiles agree.
"""
import re
from typing import Iterable, Protocol

_WORD = r"[\wऀ-ॿ]"
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?।॥])\s+|\n+")


class SkillLike(Protocol):
    id: str
    name_en: str
    name_hi: str
    name_mr: str
    synonyms: list


def _terms(skill: SkillLike) -> list[str]:
    raw = [skill.name_en, skill.name_hi, skill.name_mr, *(skill.synonyms or [])]
    return sorted({t.strip().casefold() for t in raw if t and t.strip()}, key=len, reverse=True)


def _pattern(term: str) -> re.Pattern:
    return re.compile(rf"(?<!{_WORD}){re.escape(term)}(?!{_WORD})", re.IGNORECASE)


def sentences(transcript: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_SPLIT.split(transcript or "") if s.strip()]


def tag_skills(transcript: str, skills: Iterable[SkillLike], limit: int = 8) -> list[dict]:
    parts = sentences(transcript)
    found: list[dict] = []
    for skill in skills:
        patterns = [_pattern(t) for t in _terms(skill)]
        for sentence in parts:
            if any(p.search(sentence) for p in patterns):
                found.append({"skill_id": skill.id, "quote": sentence, "confidence": 0.5})
                break
        if len(found) >= limit:
            break
    return found
