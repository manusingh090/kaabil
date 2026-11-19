"""The student's profile and Kaabil Card: read, share, edit, delete."""

from kaabil.core.http import ApiError
from kaabil.dto.profile import ProfileOut, ProfileUpdate, PublicCardOut
from kaabil.models import Profile
from kaabil.repositories.chat_repository import ChatRepository
from kaabil.repositories.mongo import Db
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.card_text import CardTranslator
from kaabil.services.voice_service import VoiceService
from kaabil.shared.common import Lang
from kaabil.shared.domain import KaabilCard, ProfileFields, Studies, merge_study_facts


def card_from(name: str, fields: ProfileFields, studies: Studies | None = None) -> KaabilCard:
    """The Kaabil Card: first name only, class or course and place, strengths and interests, no labels."""
    studies = studies or Studies()
    return KaabilCard(
        first_name=name.split()[0][:60] if name.strip() else "",
        studies=studies.label(),
        place=studies.place(),
        strengths=fields.skills[:6],
        interests=fields.interests[:6],
        goals=fields.goals[:3],
        proud_moment=fields.proud_moment,
    )


def to_out(profile: Profile, card: KaabilCard | None = None) -> ProfileOut:
    """[card] is the card in the reader's language; the saved English card when not given."""
    return ProfileOut(
        student_id=profile.student_id,
        fields=profile.fields,
        facts=profile.facts,
        studies=Studies.from_facts(profile.facts),
        status=profile.status,
        card=card or profile.card,
        teacher_note=profile.teacher_note,
        verified_at=profile.verified_at,
        updated_at=profile.updated_at,
    )


def not_found() -> ApiError:
    return ApiError(404, "profile_not_found", "Finish and confirm your profile first")


class ProfileService:
    def __init__(
        self,
        profiles: ProfileRepository,
        users: UserRepository,
        chats: ChatRepository,
        voice: VoiceService | None = None,
    ) -> None:
        self._profiles = profiles
        self._users = users
        self._chats = chats
        self._cards = CardTranslator(voice, profiles)

    async def _out(self, profile: Profile, lang: Lang) -> ProfileOut:
        return to_out(profile, await self._cards.card(profile, lang))

    async def get(self, student_id: str, lang: Lang = "en") -> ProfileOut:
        profile = await self._profiles.get(student_id)
        if profile is None:
            raise not_found()
        return await self._out(profile, lang)

    async def edit(self, student_id: str, body: ProfileUpdate, lang: Lang = "en") -> ProfileOut:
        """Replace the five fields. The card is rebuilt and goes back to the teacher for a check."""
        current = await self._profiles.get(student_id)
        if current is None:
            raise not_found()
        user = await self._users.get(student_id)
        card = card_from(user.name if user else "", body.fields, Studies.from_facts(current.facts))
        profile = await self._profiles.edit(student_id, body.fields, card)
        if profile is None:
            raise not_found()
        return await self._out(profile, lang)

    async def edit_studies(self, student_id: str, studies: Studies, lang: Lang = "en") -> ProfileOut:
        """Replace class or course and place. On the card, so it goes back to the teacher for a check."""
        current = await self._profiles.get(student_id)
        if current is None:
            raise not_found()
        user = await self._users.get(student_id)
        card = card_from(user.name if user else "", current.fields, studies)
        facts = merge_study_facts(current.facts, studies)
        profile = await self._profiles.edit(student_id, current.fields, card, facts)
        if profile is None:
            raise not_found()
        return await self._out(profile, lang)

    async def delete(self, student_id: str) -> None:
        """Delete the profile, its card and every conversation it came from. Safe to repeat."""
        if await self._chats.busy(student_id):
            raise ApiError(
                409, "message_in_progress", "Wait for the current answer to finish, then try again"
            )
        await self._chats.forget_student(student_id)
        await self._profiles.delete(student_id)

    async def public_card(self, share_code: str, lang: Lang = "en") -> PublicCardOut:
        profile = await self._profiles.by_share_code(share_code)
        if profile is None or profile.card is None:
            raise ApiError(404, "card_not_found", "No Kaabil Card with this code")
        card = await self._cards.card(profile, lang)
        assert card is not None
        return PublicCardOut(card=card)


def make_profile_service(db: Db, voice: VoiceService | None = None) -> ProfileService:
    return ProfileService(ProfileRepository(db), UserRepository(db), ChatRepository(db), voice)
