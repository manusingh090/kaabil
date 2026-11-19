"""The Kaabil Card in the reader's language: translated once, saved, redone when the card changes,
and English when translation fails."""

import asyncio
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo import AsyncMongoClient

from kaabil.core.config import Settings
from kaabil.integrations.sarvam import SarvamError, Transcript
from kaabil.main import create_app
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.services.card_text import CardTranslator, card_words, fingerprint, text_from
from kaabil.services.voice_service import VoiceService
from kaabil.shared.common import Lang
from kaabil.shared.domain import KaabilCard, ProfileFields
from tests.agent_fakes import FakeApi, story_answers
from tests.conftest import MONGO_URL
from tests.test_chat_api import bearer, install_api, login
from tests.test_chat_api import settings as settings
from tests.test_profile_api import saved_profile

STUDENT = "665f1c2ab3e4d5f6a7b8c9d1"
CARD = KaabilCard(
    first_name="Rahul",
    studies="B.Com, year 2",
    place="Satara, Maharashtra",
    strengths=["phone repair"],
    interests=["electronics", "cricket"],
    goals=["work with computers"],
    proud_moment="fixed the school speaker",
    share_code="K7Q2M9XA",
)


class FakeTranslate:
    """Sarvam stand-in: prefixes each line with the language; can merge lines or fail."""

    def __init__(self, *, merge_lines: bool = False, fail: bool = False) -> None:
        self.calls: list[str] = []
        self.merge_lines = merge_lines
        self.fail = fail

    async def speech_to_text(self, audio: bytes, filename: str, lang: Lang) -> Transcript:
        raise AssertionError("not used")

    async def translate(self, text: str, source: Lang, target: Lang, *, words: bool = False) -> str:
        self.calls.append(text)
        if self.fail:
            raise SarvamError("Sarvam /translate answered 429", status=429)
        lines = [f"{target}:{line}" for line in text.split("\n")]
        return " ".join(lines) if self.merge_lines and len(lines) > 1 else "\n".join(lines)

    async def text_to_speech(self, text: str, lang: Lang, pace: float = 1.0) -> bytes:
        return b""

    async def aclose(self) -> None:
        pass


def test_words_go_back_to_the_right_places() -> None:
    words = card_words(CARD)
    assert words[:2] == ["B.Com, year 2", "Satara, Maharashtra"] and words[-1] == "fixed the school speaker"
    text = text_from(CARD, [w.upper() for w in words], "f")
    assert text.interests == ["ELECTRONICS", "CRICKET"] and text.place == "SATARA, MAHARASHTRA"
    assert text.proud_moment == "FIXED THE SCHOOL SPEAKER" and text.goals == ["WORK WITH COMPUTERS"]
    assert fingerprint(CARD) != fingerprint(CARD.model_copy(update={"goals": ["teaching"]}))


def run(speech: FakeTranslate, mongo_db_name: str, steps: Any, card: KaabilCard = CARD) -> None:
    async def work() -> None:
        client: AsyncMongoClient[dict[str, Any]] = AsyncMongoClient(MONGO_URL)
        try:
            repo = ProfileRepository(client[mongo_db_name])
            await repo.confirm(STUDENT, ProfileFields(), card, "message-0001")
            translator = CardTranslator(VoiceService(speech), repo)
            await steps(repo, translator)
        finally:
            await client.close()

    asyncio.run(work())


def test_translated_once_then_read_from_the_profile(mongo_db_name: str) -> None:
    speech = FakeTranslate()

    async def steps(repo: ProfileRepository, translator: CardTranslator) -> None:
        profile = await repo.get(STUDENT)
        assert profile is not None
        hindi = await translator.card(profile, "hi")
        assert hindi is not None and hindi.lang == "hi"
        assert hindi.interests == ["hi:electronics", "hi:cricket"] and hindi.studies == "hi:B.Com, year 2"
        assert profile.card is not None
        assert (hindi.first_name, hindi.share_code, hindi.verified) == (
            "Rahul",
            profile.card.share_code,
            False,
        )
        assert len(speech.calls) == 1, "the whole card in one call"
        again = await repo.get(STUDENT)
        assert again is not None and await translator.card(again, "hi") == hindi
        assert len(speech.calls) == 1, "saved: no second call"
        english = await translator.card(again, "en")
        assert english == again.card and english is not None and english.lang == "en"

    run(speech, mongo_db_name, steps)


def test_a_changed_card_is_translated_again(mongo_db_name: str) -> None:
    speech = FakeTranslate()

    async def steps(repo: ProfileRepository, translator: CardTranslator) -> None:
        profile = await repo.get(STUDENT)
        assert profile is not None
        await translator.card(profile, "mr")
        changed = CARD.model_copy(update={"goals": ["teaching"]})
        edited = await repo.edit(STUDENT, profile.fields, changed)
        assert edited is not None
        marathi = await translator.card(edited, "mr")
        assert marathi is not None and marathi.goals == ["mr:teaching"] and len(speech.calls) == 2

    run(speech, mongo_db_name, steps)


def test_merged_lines_fall_back_to_one_call_per_piece(mongo_db_name: str) -> None:
    speech = FakeTranslate(merge_lines=True)

    async def steps(repo: ProfileRepository, translator: CardTranslator) -> None:
        profile = await repo.get(STUDENT)
        assert profile is not None
        hindi = await translator.card(profile, "hi")
        assert hindi is not None and hindi.strengths == ["hi:phone repair"]
        assert len(speech.calls) == 1 + len(card_words(CARD))

    run(speech, mongo_db_name, steps)


def test_failed_translation_shows_english_and_saves_nothing(mongo_db_name: str) -> None:
    speech = FakeTranslate(fail=True)

    async def steps(repo: ProfileRepository, translator: CardTranslator) -> None:
        profile = await repo.get(STUDENT)
        assert profile is not None
        card = await translator.card(profile, "hi")
        assert card == profile.card and card is not None and card.lang == "en"
        saved = await repo.get(STUDENT)
        assert saved is not None and saved.card_text == {}

    run(speech, mongo_db_name, steps)


def test_without_sarvam_the_card_stays_english(mongo_db_name: str) -> None:
    async def work() -> None:
        client: AsyncMongoClient[dict[str, Any]] = AsyncMongoClient(MONGO_URL)
        try:
            repo = ProfileRepository(client[mongo_db_name])
            profile = await repo.confirm(STUDENT, ProfileFields(), CARD, "message-0001")
            assert await CardTranslator(None, repo).card(profile, "hi") == profile.card
        finally:
            await client.close()

    asyncio.run(work())


@pytest.fixture
def client(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    install_api(monkeypatch, FakeApi(story_answers()))
    monkeypatch.setattr(
        "kaabil.services.chat_service.build_voice_service", lambda _: VoiceService(FakeTranslate())
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def test_profile_and_shared_card_in_the_asked_language(client: TestClient) -> None:
    token = login(client)["access_token"]
    code = saved_profile(client, token)["card"]["share_code"]
    hindi = client.get("/profile/me", params={"lang": "hi"}, headers=bearer(token)).json()
    assert hindi["card"]["lang"] == "hi" and hindi["card"]["strengths"] == ["hi:phone repair"]
    assert hindi["fields"]["skills"] == ["phone repair"], "the profile itself stays in English"
    assert client.get(f"/cards/{code}").json()["card"]["lang"] == "en", "shared links are English by default"
    marathi = client.get(f"/cards/{code}", params={"lang": "mr"}).json()["card"]
    assert marathi["lang"] == "mr" and marathi["interests"] == ["mr:electronics"]
    assert client.get(f"/cards/{code}", params={"lang": "fr"}).status_code == 422
