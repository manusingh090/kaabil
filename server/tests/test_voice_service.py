import asyncio

import pytest

from kaabil.core.config import load_settings
from kaabil.integrations.sarvam import Transcript
from kaabil.services.voice_service import AudioTooLong, VoiceService, build_voice_service
from kaabil.shared.common import Lang
from tests.wav import silent_wav

CSS = "Central Sector Scholarship"
CSS_HI = "सेंट्रल सेक्टर स्कॉलरशिप"


class FakeSarvam:
    """Records calls and answers like Sarvam would."""

    def __init__(self, transcript: str = "", translations: dict[str, str] | None = None) -> None:
        self.transcript = transcript
        self.translations = translations or {}
        self.calls: list[tuple[str, ...]] = []
        self.closed = False

    async def speech_to_text(self, audio: bytes, filename: str, lang: Lang) -> Transcript:
        self.calls.append(("stt", lang))
        return Transcript(text=self.transcript, language_code=None, request_id=None)

    async def translate(self, text: str, source: Lang, target: Lang, *, words: bool = False) -> str:
        self.calls.append(("translate", text, source, target))
        return self.translations[text]

    async def text_to_speech(self, text: str, lang: Lang, pace: float = 1.0) -> bytes:
        self.calls.append(("tts", text, lang))
        return b"RIFF-fake"

    async def aclose(self) -> None:
        self.closed = True


def test_hindi_answer_is_heard_and_translated_for_the_agents() -> None:
    hindi = "मैं खेत में पापा की मदद करता हूँ, फिर लोगों के फोन ठीक करता हूँ"
    english = "I help my father in the field, then fix people's phones"
    fake = FakeSarvam(transcript=hindi, translations={hindi: english})
    heard = asyncio.run(VoiceService(fake).hear(silent_wav(4), "a.wav", "hi"))
    assert (heard.text, heard.text_en, heard.clear) == (hindi, english, True)
    assert fake.calls == [("stt", "hi"), ("translate", hindi, "hi", "en")]


def test_english_answer_skips_translation() -> None:
    fake = FakeSarvam(transcript="I repair phones")
    heard = asyncio.run(VoiceService(fake).hear(silent_wav(2), "a.wav", "en"))
    assert heard.text_en == "I repair phones"
    assert fake.calls == [("stt", "en")]


def test_silence_is_not_clear_and_is_not_translated() -> None:
    fake = FakeSarvam(transcript="")
    heard = asyncio.run(VoiceService(fake).hear(silent_wav(2), "a.wav", "mr"))
    assert not heard.clear
    assert fake.calls == [("stt", "mr")]


def test_clips_over_thirty_seconds_are_refused_before_calling_sarvam() -> None:
    fake = FakeSarvam()
    with pytest.raises(AudioTooLong, match="31"):
        asyncio.run(VoiceService(fake).hear(silent_wav(31), "a.wav", "hi"))
    assert fake.calls == []


def test_reply_is_translated_with_scheme_names_locked_and_numbers_spoken() -> None:
    reply = f"The {CSS} gives 12000 rupees a year."
    fake = FakeSarvam(translations={"The __T1__ gives 12000 rupees a year.": "__T1__ साल में 12000 रुपये देती है।"})
    spoken = asyncio.run(VoiceService(fake).say(reply, "hi", names={CSS: CSS_HI}))
    assert spoken.text == f"{CSS_HI} साल में 12000 रुपये देती है।"
    assert spoken.lost_terms == []
    assert fake.calls[-1] == ("tts", f"{CSS_HI} साल में बारह हज़ार रुपये देती है।", "hi")


def test_english_reply_is_spoken_without_translation() -> None:
    fake = FakeSarvam()
    spoken = asyncio.run(VoiceService(fake).say("You are 72% done.", "en"))
    assert spoken.text == "You are 72% done."
    assert fake.calls == [("tts", "You are seventy two percent done.", "en")]


def test_no_key_means_no_voice_service() -> None:
    assert build_voice_service(load_settings({})) is None
    service = build_voice_service(load_settings({"SARVAM_API_KEY": "sk_test"}))
    assert service is not None
    asyncio.run(service.aclose())
