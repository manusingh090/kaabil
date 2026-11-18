"""Glossary lock: keep names (such as scheme names) from being translated word by word.

Before translating, each name is swapped for a placeholder such as __T1__. After translating, the
placeholder is replaced by the name chosen for the target language. Sarvam's translate API has no
glossary option, so this is done here (docs/KAABIL.md section 8: "Central Sector Scholarship" came
back as a literal Hindi phrase students could not find on the portal).
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class LockedTerm:
    placeholder: str
    source: str
    target: str


# Translators sometimes add spaces or drop an underscore around a placeholder; accept those.
_PLACEHOLDER = re.compile(r"_{1,2}\s*T\s*(\d+)\s*_{1,2}")


def lock(text: str, names: dict[str, str]) -> tuple[str, list[LockedTerm]]:
    """Replace every name in `names` (source name to target-language name) with a placeholder.

    Longer names are locked first, so "Central Sector Scholarship" wins over "Scholarship".
    """
    locked: list[LockedTerm] = []
    for source in sorted(names, key=len, reverse=True):
        pattern = re.compile(re.escape(source), re.IGNORECASE)
        if not pattern.search(text):
            continue
        term = LockedTerm(placeholder=f"__T{len(locked) + 1}__", source=source, target=names[source])
        text = pattern.sub(term.placeholder, text)
        locked.append(term)
    return text, locked


def unlock(text: str, locked: list[LockedTerm]) -> tuple[str, list[LockedTerm]]:
    """Put the target names back. Returns the text and any terms whose placeholder went missing."""
    by_number = {term.placeholder.strip("_T"): term for term in locked}
    seen: set[str] = set()

    def put_back(match: re.Match[str]) -> str:
        term = by_number.get(match.group(1))
        if term is None:
            return match.group(0)
        seen.add(term.placeholder)
        return term.target

    restored = _PLACEHOLDER.sub(put_back, text)
    return restored, [term for term in locked if term.placeholder not in seen]
