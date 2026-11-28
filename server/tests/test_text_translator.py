"""All text in the reader's language: what gets translated, what never does, scheme names locked,
translations kept so each text is translated once, and English when translation fails."""

from __future__ import annotations

import asyncio
from typing import Any

from kaabil.models.translations import TextTranslation
from kaabil.services.text_translator import TextTranslator, wants_translation
from kaabil.shared.common import Lang


class FakeVoice:
    def __init__(self, fail: bool = False) -> None:
        self.calls: list[str] = []
        self.fail = fail

    async def translate_text(self, text: str, source: Lang, target: Lang) -> str:
        self.calls.append(text)
        if self.fail:
            raise RuntimeError("Sarvam is down")
        return f"[{target}] {text}"


class FakeRows:
    def __init__(self) -> None:
        self.saved: dict[str, str] = {}

    async def get_many(self, ids: Any) -> dict[str, str]:
        return {i: self.saved[i] for i in ids if i in self.saved}

    async def save_many(self, rows: list[TextTranslation]) -> None:
        self.saved.update({r.id: r.text for r in rows})


class Entry:
    name = "Central Sector Scholarship"
    short_name = "CSSS"


class FakeSchemes:
    async def catalogue(self) -> list[Entry]:
        return [Entry()]


def translator(voice: FakeVoice, rows: FakeRows) -> TextTranslator:
    return TextTranslator(voice, rows, FakeSchemes())  # type: ignore[arg-type]


def test_only_words_for_people_are_translated() -> None:
    assert wants_translation("label", "Accounts Executive / Tally + GST course")
    assert wants_translation(None, "3-6 months")
    for key, value in [
        ("id", "abc"),
        ("career_id", "talathi"),
        ("where", "district"),
        ("url", "https://scholarships.gov.in"),
        ("quote", "Students who are not availing any other scholarship"),
        ("phone", "+919800000001"),
        ("summary", "पहले से हिंदी में"),
        ("updated_at", "2026-11-28T10:00:00"),
        ("status", "not_sure"),
        ("note", "₹12,000"),
    ]:
        assert not wants_translation(key, value), (key, value)


def test_a_response_is_translated_once_and_scheme_names_stay() -> None:
    voice, rows = FakeVoice(), FakeRows()
    data = {
        "id": "x1",
        "status": "eligible",
        "cards": [{"title": "Shop helper", "steps": ["Learn Tally", "Shop helper"]}],
        "scheme": {
            "name": "Central Sector Scholarship",
            "benefit": "Central Sector Scholarship pays ₹12,000",
        },
        "clause": {"text": "Students with gross parental income upto 4.5 lakh"},
        "sources": [{"name": "DVET Maharashtra fee page"}],
    }
    out = asyncio.run(translator(voice, rows).tree(data, "hi"))
    assert out["id"] == "x1" and out["status"] == "eligible"
    assert out["cards"][0] == {"title": "[hi] Shop helper", "steps": ["[hi] Learn Tally", "[hi] Shop helper"]}
    assert out["scheme"]["name"] == "Central Sector Scholarship", "a scheme name is never translated"
    assert out["scheme"]["benefit"] == "[hi] Central Sector Scholarship pays ₹12,000"
    assert out["clause"] == data["clause"] and out["sources"] == data["sources"], "official words stay"
    assert "__T1__ pays ₹12,000" in voice.calls, "the name is locked while translating"
    assert len(voice.calls) == 3, "each distinct text once"

    again = asyncio.run(translator(voice, rows).tree(data, "hi"))
    assert again == out and len(voice.calls) == 3, "kept translations are reused"
    assert asyncio.run(translator(voice, rows).tree(data, "en")) == data


def test_english_when_translation_fails_and_nothing_is_kept() -> None:
    voice, rows = FakeVoice(fail=True), FakeRows()
    data = {"summary": "Looks fine"}
    assert asyncio.run(translator(voice, rows).tree(data, "mr")) == data
    assert rows.saved == {}


def test_no_credits_pauses_sarvam_so_screens_stay_fast(monkeypatch: Any) -> None:
    from kaabil.services import text_translator

    monkeypatch.setattr(text_translator, "_paused_until", 0.0)

    class NoCredits(FakeVoice):
        async def translate_text(self, text: str, source: Lang, target: Lang) -> str:
            self.calls.append(text)
            raise RuntimeError("Sarvam /translate answered 402")

    voice, rows = NoCredits(), FakeRows()
    data = {"a": "Shop helper", "b": "Learn Tally"}
    assert asyncio.run(translator(voice, rows).tree(data, "hi")) == data
    first = len(voice.calls)
    assert first <= 2, "no retries on 402"
    assert asyncio.run(translator(voice, rows).tree({"c": "Field sales"}, "hi")) == {"c": "Field sales"}
    assert len(voice.calls) == first, "Sarvam is not asked again while paused"
