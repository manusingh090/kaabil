"""Every word a student reads in their language (Hindi or Marathi).

Agents and catalogues work in English. Before a response goes out, its English strings are translated
with Sarvam (`mayura:v1`, the respectful, gender-neutral model used for Kaabil's replies) and each
translation is kept in `text_translations`, so the next reader gets it at once. Ids, links, codes,
dates, official quotes and anything already in Devanagari are left alone, and scheme names are locked
so they come back exactly as written (students search for them on the portal). If Sarvam is not set up
or a call fails, that text stays in English and is tried again next time.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
from typing import Any

from kaabil.models.translations import TextTranslation
from kaabil.repositories.mongo import Db
from kaabil.repositories.scheme_repository import SchemeRepository
from kaabil.repositories.translation_repository import TranslationRepository
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.glossary import lock, unlock
from kaabil.services.voice_service import VoiceService
from kaabil.shared.common import Lang

logger = logging.getLogger(__name__)

VERSION = 1
"""Raise when the way texts are translated changes, so kept translations are made again."""

CONCURRENCY = 3
"""Sarvam answers 429 (too many requests) when more run at once."""
RETRIES = 3
NO_RETRY = ("answered 400", "answered 401", "answered 402", "answered 403")
"""Bad request, bad key, no credits or not allowed: trying again cannot help."""
PAUSE_SECONDS = 600.0
"""After such an answer, Sarvam is not asked again for this long (every screen would wait otherwise)."""
BUDGET_SECONDS = 6.0
"""The most a response waits for new translations; what is not done by then shows in English."""

_paused_until = 0.0
MAX_CHARS = 900

SKIP_KEYS = frozenset(
    {
        "lang",
        "where",
        "status",
        "kind",
        "sub_kind",
        "basis",
        "url",
        "link",
        "phone",
        "code",
        "share_code",
        "camera",
        "software",
        "edited_with",
        "ai_tool",
        "quote",
        "short_name",
        "official_source",
        "verdict",
        "decision",
        "level",
        "period",
        "per",
        "role_key",
        "text_key",
        "employer_phone",
        "first_name",
        "name_en",
        "screen",
        "currency",
        "unit",
        "icon",
    }
)
"""Keys whose values are never translated: codes, enums, names of people, quotes of official text."""

SKIP_TREES = frozenset({"clause", "clauses", "source", "sources", "official_modules"})
"""Keys whose whole value stays as written: official clause text and the names of sources, which a
student or teacher looks up word for word."""

NAMED_KINDS = frozenset({"institute", "mentor", "opening"})
"""Map pins whose title is a name (a college, a person, an organisation's opening): kept as written."""

TERMS: dict[str, dict[Lang, str]] = {
    "Talathi": {"en": "Talathi", "hi": "तलाठी", "mr": "तलाठी"},
    "Tally": {"en": "Tally", "hi": "टैली", "mr": "टॅली"},
    "Kaabil": {"en": "Kaabil", "hi": "काबिल", "mr": "काबिल"},
}
"""Words Sarvam gets wrong on its own (Talathi came back as "teacher"): locked like scheme names."""

_DEVANAGARI = re.compile("[ऀ-ॿ]")
_LETTER = re.compile("[A-Za-z]")
_CODE = re.compile(r"^[a-z0-9_.:\-/]+$")  # ids, slugs, enum values
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")


def wants_translation(key: str | None, value: str) -> bool:
    if key is not None and (key in SKIP_KEYS or key == "id" or key.endswith("_id") or key.endswith("_ids")):
        return False
    text = value.strip()
    return (
        bool(_LETTER.search(text))
        and not _DEVANAGARI.search(text)
        and not _CODE.match(text)
        and not _DATE.match(text)
        and not text.startswith(("http://", "https://", "mailto:", "tel:"))
        and len(text) <= MAX_CHARS
    )


def _kept(node: dict[str, Any], key: str, keep: frozenset[str]) -> bool:
    return key in SKIP_TREES or key in keep or (key == "title" and node.get("kind") in NAMED_KINDS)


def collect(node: Any, out: set[str], key: str | None = None, keep: frozenset[str] = frozenset()) -> None:
    """Every translatable string in a JSON tree."""
    if isinstance(node, str):
        if wants_translation(key, node):
            out.add(node)
    elif isinstance(node, dict):
        for k, v in node.items():
            if not _kept(node, k, keep):
                collect(v, out, k, keep)
    elif isinstance(node, list):
        for v in node:
            collect(v, out, key, keep)


def replace(
    node: Any, words: dict[str, str], key: str | None = None, keep: frozenset[str] = frozenset()
) -> Any:
    if isinstance(node, str):
        return words.get(node, node) if wants_translation(key, node) else node
    if isinstance(node, dict):
        return {k: v if _kept(node, k, keep) else replace(v, words, k, keep) for k, v in node.items()}
    if isinstance(node, list):
        return [replace(v, words, key, keep) for v in node]
    return node


def pause(exc: Exception) -> None:
    """Stop asking Sarvam for a while after an answer that retrying cannot fix (such as 402, no credits)."""
    global _paused_until
    if time.monotonic() >= _paused_until:
        logger.warning("translation paused for %d s: %s", PAUSE_SECONDS, exc)
    _paused_until = time.monotonic() + PAUSE_SECONDS


def fingerprint(text: str, lang: Lang) -> str:
    digest = hashlib.sha256(f"{VERSION}\n{text}".encode()).hexdigest()[:40]
    return f"{lang}:{digest}"


class TextTranslator:
    def __init__(
        self,
        voice: VoiceService | None,
        rows: TranslationRepository,
        schemes: SchemeRepository,
        users: UserRepository | None = None,
    ) -> None:
        self._voice = voice
        self._rows = rows
        self._schemes = schemes
        self._users = users
        self._names: dict[str, str] | None = None

    async def reader_lang(self, user_id: str | None, asked: Lang | None) -> Lang:
        """The language asked for, else the account's, else English."""
        if asked is not None:
            return asked
        if user_id is not None and self._users is not None:
            user = await self._users.get(user_id)
            if user is not None:
                return user.lang
        return "en"

    async def _locked_names(self) -> dict[str, str]:
        """Scheme names (and short names) stay exactly as written."""
        if self._names is None:
            names: dict[str, str] = {}
            for entry in await self._schemes.catalogue():
                names[entry.name] = entry.name
                names[entry.short_name] = entry.short_name
            self._names = names
        return self._names

    async def texts(self, texts: list[str], lang: Lang) -> dict[str, str]:
        """English text to its translation; texts that could not be translated are left out."""
        if lang == "en" or not texts:
            return {}
        ids = {t: fingerprint(t, lang) for t in texts}
        kept = await self._rows.get_many(ids.values())
        out = {t: kept[i] for t, i in ids.items() if i in kept}
        missing = [t for t in texts if t not in out]
        if missing and self._voice is not None and time.monotonic() >= _paused_until:
            names = {**await self._locked_names(), **{k: v[lang] for k, v in TERMS.items()}}
            gate = asyncio.Semaphore(CONCURRENCY)
            voice = self._voice

            async def one(text: str) -> tuple[str, str | None]:
                if text in names:
                    return text, text
                locked_text, terms = lock(text, names)
                translated = None
                async with gate:
                    for attempt in range(RETRIES):
                        try:
                            translated = await voice.translate_text(locked_text, "en", lang)
                            break
                        except Exception as exc:  # busy or down: wait and try again
                            if any(code in str(exc) for code in NO_RETRY):
                                pause(exc)
                                break
                            if attempt == RETRIES - 1:
                                logger.warning("translation failed: %s", exc)
                                break
                            await asyncio.sleep(1.0 + attempt * 2)
                if translated is None:  # show English; tried again on the next view
                    return text, None
                restored, lost = unlock(translated, terms)
                return text, None if lost or not restored.strip() else restored

            tasks = [asyncio.ensure_future(one(t)) for t in missing]
            finished, late = await asyncio.wait(tasks, timeout=BUDGET_SECONDS)
            for task in late:  # still going: this response shows English for these
                task.cancel()
            done = [task.result() for task in finished if task.exception() is None]
            fresh = [(t, x) for t, x in done if x is not None]
            await self._rows.save_many(
                [
                    TextTranslation.model_validate({"_id": ids[t], "lang": lang, "source": t, "text": x})
                    for t, x in fresh
                ]
            )
            out.update(fresh)
        return out

    async def tree(self, data: Any, lang: Lang, keep: frozenset[str] = frozenset()) -> Any:
        """A JSON tree (a dumped response) with its English strings in `lang`; keys in `keep` stay."""
        if lang == "en":
            return data
        found: set[str] = set()
        collect(data, found, None, keep)
        words = await self.texts(sorted(found), lang)
        return replace(data, words, None, keep) if words else data


def make_text_translator(db: Db, voice: VoiceService | None) -> TextTranslator:
    return TextTranslator(voice, TranslationRepository(db), SchemeRepository(db), UserRepository(db))
