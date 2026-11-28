"""Every alert text exists in English, Hindi and Marathi with the same placeholders, and every text_key
the code stores has a text, so no reader ever sees a key or a broken sentence."""

import re
from pathlib import Path

from kaabil.shared.notification_texts import FALLBACK, TEXTS, placeholders, render, target_for

ROOT = Path(__file__).resolve().parents[1] / "kaabil"


def test_every_text_has_three_languages_with_the_same_placeholders() -> None:
    for key, texts in TEXTS.items():
        assert set(texts) == {"en", "hi", "mr"}, key
        assert placeholders(texts["hi"]) == placeholders(texts["en"]) == placeholders(texts["mr"]), key


def test_every_text_key_the_code_stores_has_a_text() -> None:
    used: set[str] = set()
    for path in ROOT.rglob("*.py"):
        used |= set(re.findall(r'text_key="([a-z0-9_.]+)"', path.read_text(encoding="utf-8")))
        used |= set(re.findall(r'"((?:deadline|mission|mentor)\.[a-z_]+)"', path.read_text(encoding="utf-8")))
    assert used, "the search found the text keys"
    assert used <= set(TEXTS), used - set(TEXTS)


def test_missing_values_fall_back_to_a_plain_sentence() -> None:
    assert render("mission.new", {"pay": 70}, "hi") == FALLBACK["hi"]
    assert render("mission.new", {"pay": 70, "mission": "Map the well"}, "en").endswith("It pays ₹70.")


def test_targets() -> None:
    assert target_for("mission", {"mission_id": "well_map"}) is not None
    assert target_for("mission", {}) is None
    assert target_for("endorsement", {}) is not None
    assert target_for("heartbeat", {"mission_id": "x"}) is None
