"""The student's profile and Kaabil Card: read, share, edit, delete."""

from typing import get_args

from kaabil.core.http import ApiError
from kaabil.dto.profile import FactsConfirm, ProfileOut, ProfileUpdate, PublicCardOut
from kaabil.integrations.embeddings import Embedder
from kaabil.integrations.storage import GridFsStore
from kaabil.models import Profile
from kaabil.repositories.career_repository import CareerRepository
from kaabil.repositories.chat_repository import ChatRepository
from kaabil.repositories.file_repository import FileRepository
from kaabil.repositories.form_repository import FormRepository
from kaabil.repositories.mongo import Db
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.repositories.scheme_repository import SchemeRepository
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.card_text import CardTranslator
from kaabil.services.file_service import FileService
from kaabil.services.job_hire_service import JobHireService, make_job_hire_service
from kaabil.services.mentor_service import MentorService, make_mentor_service
from kaabil.services.mission_service import MissionService, make_mission_service
from kaabil.services.notification_service import NotificationService, make_notification_service
from kaabil.services.profile_vectors import ProfileVectors, profile_text_hash
from kaabil.services.voice_service import VoiceService
from kaabil.shared.common import Lang
from kaabil.shared.domain import (
    CAREER_FACTS,
    Fact,
    KaabilCard,
    ProfileFields,
    Studies,
    merge_study_facts,
)
from kaabil.shared.domain import Reach as ReachValue
from kaabil.shared.domain import SchoolStream as StreamValue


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


async def save_facts(
    profiles: ProfileRepository, users: UserRepository, student_id: str, facts: list[Fact]
) -> Profile | None:
    """Save confirmed facts: replace those keys, keep the rest.

    If they change class or course or place (for example Plan my path asked for them because Know me
    had none), the Kaabil Card shows them too: it is rebuilt (same share code) and waits for the
    teacher again. Other facts are not on the card, so the card and the teacher's check stay.
    """
    current = await profiles.get(student_id)
    if current is None:
        return None
    keys = {f.key for f in facts}
    merged = [f for f in current.facts if f.key not in keys] + facts
    studies = Studies.from_facts(merged)
    if studies == Studies.from_facts(current.facts):
        return await profiles.merge_facts(student_id, facts)
    user = await users.get(student_id)
    card = card_from(user.name if user else "", current.fields, studies)
    # The five fields stay, so the profile's vector stays too.
    return await profiles.edit(student_id, current.fields, card, merged, profile_text_hash(current.fields))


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
        careers: CareerRepository | None = None,
        schemes: SchemeRepository | None = None,
        missions: MissionService | None = None,
        vectors: ProfileVectors | None = None,
        forms: FormRepository | None = None,
        files: FileService | None = None,
        mentors: MentorService | None = None,
        notifications: NotificationService | None = None,
        hires: JobHireService | None = None,
    ) -> None:
        self._mentors = mentors
        self._notifications = notifications
        self._hires = hires
        self._profiles = profiles
        self._forms = forms
        self._files = files
        self._vectors = vectors
        self._missions = missions
        self._careers = careers
        self._schemes = schemes
        self._users = users
        self._chats = chats
        self._cards = CardTranslator(voice, profiles)

    async def _out(self, profile: Profile, lang: Lang) -> ProfileOut:
        out = to_out(profile, await self._cards.card(profile, lang))
        if self._missions is not None:
            out.proofs = await self._missions.proofs(profile.student_id, lang)
        if self._hires is not None:
            out.proofs = [*out.proofs, *await self._hires.proofs(profile.student_id)]
        if self._mentors is not None:
            out.endorsements = await self._mentors.endorsements(profile.student_id)
        return out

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
        profile = await self._profiles.edit(
            student_id, body.fields, card, text_hash=profile_text_hash(body.fields)
        )
        if profile is None:
            raise not_found()
        if self._vectors is not None:
            await self._vectors.refresh(profile)  # never fails the edit; Plan my path retries
        return await self._out(profile, lang)

    async def edit_studies(self, student_id: str, studies: Studies, lang: Lang = "en") -> ProfileOut:
        """Replace class or course and place. On the card, so it goes back to the teacher for a check."""
        current = await self._profiles.get(student_id)
        if current is None:
            raise not_found()
        user = await self._users.get(student_id)
        card = card_from(user.name if user else "", current.fields, studies)
        facts = merge_study_facts(current.facts, studies)
        profile = await self._profiles.edit(
            student_id, current.fields, card, facts, profile_text_hash(current.fields)
        )
        if profile is None:
            raise not_found()
        return await self._out(profile, lang)

    async def delete(self, student_id: str) -> None:
        """Delete the profile, its card, every conversation it came from, and the student's form details,
        documents, forms and their files, and their alerts. Safe to repeat."""
        if await self._chats.busy(student_id):
            raise ApiError(
                409, "message_in_progress", "Wait for the current answer to finish, then try again"
            )
        await self._chats.forget_student(student_id)
        if self._careers is not None:
            await self._careers.delete_student(student_id)
        if self._schemes is not None:
            await self._schemes.delete_student(student_id)
        if self._missions is not None:
            await self._missions.forget(student_id)
        if self._hires is not None:
            await self._hires.forget(student_id)
        if self._forms is not None:
            await self._forms.forget(student_id)
        if self._files is not None:
            await self._files.delete_owner(student_id)  # documents, forms and filled forms
        if self._mentors is not None:
            await self._mentors.forget(student_id)
        if self._notifications is not None:
            await self._notifications.forget(student_id)
        await self._profiles.delete(student_id)

    async def confirm_facts(self, student_id: str, body: FactsConfirm, lang: Lang = "en") -> ProfileOut:
        """Facts the student agreed to at a read-back in the app. Only Plan my path's facts for now:
        study facts go through PUT /profile/me/studies, and Find money will confirm its own."""
        allowed = set(CAREER_FACTS)
        facts: list[Fact] = []
        for item in body.facts:
            if item.key not in allowed:
                raise ApiError(422, "invalid_fact", f"{item.key} cannot be confirmed here")
            if not _valid(item.key, item.value):
                raise ApiError(422, "invalid_fact", f"{item.key} has an invalid value")
            facts.append(Fact(key=item.key, value=item.value, said_as=item.said_as, confirmed=True))
        if len({f.key for f in facts}) != len(facts):
            raise ApiError(422, "invalid_fact", "Send each fact once")
        profile = await save_facts(self._profiles, self._users, student_id, facts)
        if profile is None:
            raise not_found()
        return await self._out(profile, lang)

    async def public_card(self, share_code: str, lang: Lang = "en") -> PublicCardOut:
        profile = await self._profiles.by_share_code(share_code)
        if profile is None or profile.card is None:
            raise ApiError(404, "card_not_found", "No Kaabil Card with this code")
        card = await self._cards.card(profile, lang)
        assert card is not None
        proofs = await self._missions.proofs(profile.student_id, lang) if self._missions else []
        if self._hires is not None:
            proofs = [*proofs, *await self._hires.proofs(profile.student_id)]
        endorsements = await self._mentors.endorsements(profile.student_id) if self._mentors else []
        return PublicCardOut(card=card, proofs=proofs, endorsements=endorsements)


def _valid(key: str, value: object) -> bool:
    if key == "age":
        return isinstance(value, int) and not isinstance(value, bool) and 10 <= value <= 40
    if key == "school_stream":
        return value in get_args(StreamValue)
    if key == "can_relocate":
        return value in get_args(ReachValue)
    return False


def make_profile_service(
    db: Db, voice: VoiceService | None = None, embedder: Embedder | None = None
) -> ProfileService:
    profiles = ProfileRepository(db)
    return ProfileService(
        profiles,
        UserRepository(db),
        ChatRepository(db),
        voice,
        CareerRepository(db),
        SchemeRepository(db),
        make_mission_service(db),
        ProfileVectors(profiles, embedder),
        FormRepository(db),
        FileService(FileRepository(db), GridFsStore(db), None),  # deleting needs no key
        make_mentor_service(db),
        make_notification_service(db),
        make_job_hire_service(db),
    )
