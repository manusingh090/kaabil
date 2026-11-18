import pytest

from kaabil.models import Profile
from kaabil.repositories.mongo import Db
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.shared.domain import KaabilCard, ProfileFields
from tests.test_user_repository import with_db


@pytest.mark.parametrize("stale_read", [False, True])
def test_confirmation_is_idempotent_and_a_new_confirmation_requests_teacher_review(
    mongo_db_name: str, monkeypatch: pytest.MonkeyPatch, stale_read: bool
) -> None:
    async def work(db: Db) -> None:
        repo = ProfileRepository(db)
        sid = "665f1c2ab3e4d5f6a7b8c9d1"
        fields = ProfileFields(daily_life="$activity", skills=["$repair"])
        card = KaabilCard(first_name="Rahul", strengths=["$repair"], interests=[], goals=[])
        first = await repo.confirm(sid, fields, card, "confirmation-0001")
        assert first.fields.daily_life == "$activity" and first.version == 1
        await db["profiles"].update_one(
            {"_id": first.id}, {"$set": {"status": "verified", "card.verified": True}}
        )

        async def missed_previous(student_id: str) -> Profile | None:
            return None

        with monkeypatch.context() as patch:
            if stale_read:
                patch.setattr(repo, "get", missed_previous)
            same = await repo.confirm(sid, fields, card, "confirmation-0001")
        assert (
            same.status == "verified" and same.version == 1 and same.card is not None and same.card.verified
        )
        changed = await repo.confirm(sid, fields, card, "confirmation-0002")
        assert changed.id == first.id and changed.version == 2 and changed.status == "waiting_teacher"
        assert changed.card is not None and not changed.card.verified

    with_db(mongo_db_name, work)
