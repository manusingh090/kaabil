"""The Kaabil Card in the reader's language.

The card is saved in English (agents only work in English). When it is shown in Hindi or Marathi,
its words are translated once with Sarvam and saved with the profile, keyed by a fingerprint of the
English words, so later views cost nothing. If translation fails, the English card is shown and
nothing is saved, so the next view tries again.
"""

from __future__ import annotations

import hashlib
import json
import logging

from kaabil.integrations.sarvam import SarvamError
from kaabil.models import Profile
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.services.voice_service import VoiceService
from kaabil.shared.common import Lang
from kaabil.shared.domain import CardText, KaabilCard

logger = logging.getLogger(__name__)

TRANSLATION_VERSION = 2
"""Raise when the way cards are translated changes, so saved translations are made again.
2: card words use sarvam-translate:v1 instead of mayura:v1."""

MAX_BATCH_CHARS = 900
"""One translation call for the whole card when it fits (the reply model takes 1,000 characters)."""


def card_words(card: KaabilCard) -> list[str]:
    """Every piece of text on the card, in a fixed order."""
    return [
        *([card.studies] if card.studies else []),
        *([card.place] if card.place else []),
        *card.strengths,
        *card.interests,
        *card.goals,
        *([card.proud_moment] if card.proud_moment else []),
    ]


def fingerprint(card: KaabilCard) -> str:
    """Changes when the card's English words change, or when TRANSLATION_VERSION is raised."""
    data = json.dumps([TRANSLATION_VERSION, card_words(card)], ensure_ascii=False)
    return hashlib.sha256(data.encode()).hexdigest()


def with_text(card: KaabilCard, text: CardText, lang: Lang) -> KaabilCard:
    return card.model_copy(
        update={
            "lang": lang,
            "studies": text.studies,
            "place": text.place,
            "strengths": text.strengths,
            "interests": text.interests,
            "goals": text.goals,
            "proud_moment": text.proud_moment,
        }
    )


def text_from(card: KaabilCard, words: list[str], source: str) -> CardText:
    """Put translated [words] back in the card's slots (same order as `card_words`)."""
    it = iter(words)
    return CardText(
        source=source,
        studies=next(it) if card.studies else None,
        place=next(it) if card.place else None,
        strengths=[next(it) for _ in card.strengths],
        interests=[next(it) for _ in card.interests],
        goals=[next(it) for _ in card.goals],
        proud_moment=next(it) if card.proud_moment else None,
    )


class CardTranslator:
    def __init__(self, voice: VoiceService | None, profiles: ProfileRepository) -> None:
        self._voice = voice
        self._profiles = profiles

    async def _translate(self, words: list[str], lang: Lang) -> list[str]:
        assert self._voice is not None
        joined = "\n".join(words)
        if len(joined) <= MAX_BATCH_CHARS and all("\n" not in w for w in words):
            lines = [
                line.strip()
                for line in (await self._voice.translate_words(joined, "en", lang)).split("\n")
                if line.strip()
            ]
            if len(lines) == len(words):
                return lines
        # The translator merged or split lines: one call per piece instead.
        return [(await self._voice.translate_words(w, "en", lang)).strip() or w for w in words]

    async def card(self, profile: Profile, lang: Lang) -> KaabilCard | None:
        """[profile]'s card in [lang]; English when lang is English, voice is off or translation fails."""
        card = profile.card
        if card is None or lang == "en" or self._voice is None:
            return card
        words = card_words(card)
        if not words:
            return card.model_copy(update={"lang": lang})
        source = fingerprint(card)
        saved = profile.card_text.get(lang)
        if saved is not None and saved.source == source:
            return with_text(card, saved, lang)
        try:
            text = text_from(card, await self._translate(words, lang), source)
        except SarvamError as exc:
            logger.warning("Card translation unavailable; showing English: %s", type(exc).__name__)
            return card
        await self._profiles.save_card_text(profile.student_id, lang, text)
        return with_text(card, text, lang)
