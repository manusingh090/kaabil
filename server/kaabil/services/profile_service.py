"""The student's profile and Kaabil Card: read, share, edit, delete."""

from kaabil.core.http import ApiError
from kaabil.dto.profile import ProfileOut, PublicCardOut
from kaabil.repositories.mongo import Db
from kaabil.repositories.profile_repository import ProfileRepository


class ProfileService:
    def __init__(self, profiles: ProfileRepository) -> None:
        self._profiles = profiles

    async def get(self, student_id: str) -> ProfileOut:
        profile = await self._profiles.get(student_id)
        if profile is None:
            raise ApiError(404, "profile_not_found", "Finish and confirm your profile first")
        return ProfileOut(
            student_id=profile.student_id,
            fields=profile.fields,
            facts=profile.facts,
            status=profile.status,
            card=profile.card,
            teacher_note=profile.teacher_note,
            verified_at=profile.verified_at,
            updated_at=profile.updated_at,
        )

    async def public_card(self, share_code: str) -> PublicCardOut:
        profile = await self._profiles.by_share_code(share_code)
        if profile is None or profile.card is None:
            raise ApiError(404, "card_not_found", "No Kaabil Card with this code")
        return PublicCardOut(card=profile.card)


def make_profile_service(db: Db) -> ProfileService:
    return ProfileService(ProfileRepository(db))
