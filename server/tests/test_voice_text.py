import pytest

from kaabil.services.glossary import lock, unlock
from kaabil.services.numwords import speakable

CSS = "Central Sector Scholarship"
CSS_HI = "सेंट्रल सेक्टर स्कॉलरशिप"


@pytest.mark.parametrize(
    ("text", "lang", "spoken"),
    [
        ("दसवीं में 72%", "hi", "दसवीं में बहत्तर प्रतिशत"),
        ("72%", "mr", "बाहत्तर टक्के"),
        ("₹1,50,000", "en", "one lakh fifty thousand rupees"),
        ("OTP 482916", "hi", "OTP चार आठ दो नौ एक छह"),
        ("९८", "hi", "अट्ठानबे"),
        ("no numbers here", "en", "no numbers here"),
    ],
)
def test_numbers_are_spoken_as_words(text: str, lang: str, spoken: str) -> None:
    assert speakable(text, lang) == spoken  # type: ignore[arg-type]


def test_scheme_names_survive_translation() -> None:
    locked_text, terms = lock("You may qualify for the central sector scholarship this year.", {CSS: CSS_HI})
    assert locked_text == "You may qualify for the __T1__ this year."
    translated = "आप इस साल __T1__ के लिए योग्य हो सकते हैं।"
    restored, missing = unlock(translated, terms)
    assert restored == f"आप इस साल {CSS_HI} के लिए योग्य हो सकते हैं।"
    assert missing == []


def test_longer_names_are_locked_first() -> None:
    text, terms = lock(
        "Central Sector Scholarship is a Scholarship.", {"Scholarship": "स्कॉलरशिप", CSS: CSS_HI}
    )
    assert text == "__T1__ is a __T2__."
    assert [t.source for t in terms] == [CSS, "Scholarship"]


def test_placeholder_mangled_by_the_translator_is_still_found() -> None:
    _, terms = lock(f"Apply for {CSS}.", {CSS: CSS_HI})
    restored, missing = unlock("__ T1 _ के लिए आवेदन करें।", terms)
    assert restored == f"{CSS_HI} के लिए आवेदन करें।"
    assert missing == []


def test_a_lost_placeholder_is_reported() -> None:
    _, terms = lock(f"Apply for {CSS}.", {CSS: CSS_HI})
    restored, missing = unlock("आवेदन करें।", terms)
    assert restored == "आवेदन करें।"
    assert [t.source for t in missing] == [CSS]
