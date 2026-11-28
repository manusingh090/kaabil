"""Store a student-confirmed profile once, including across retries after a process restart."""

from __future__ import annotations

import secrets
from typing import Any

from pymongo import ReturnDocument

from kaabil.models import Profile
from kaabil.repositories.mongo import Db, new_id
from kaabil.shared.common import Lang, utcnow
from kaabil.shared.domain import CardText, Fact, KaabilCard, ProfileFields, Studies, merge_study_facts
from kaabil.shared.vectors import TextVector

SHARE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I, easy to read aloud


def new_share_code() -> str:
    return "".join(secrets.choice(SHARE_ALPHABET) for _ in range(8))


def _vector_changes(keep_hash: str | None) -> dict[str, Any]:
    """Keep the stored vector only when it was made from the same text (`keep_hash`), else clear it."""
    names = ("embedding", "embedding_model", "embedding_hash")
    if keep_hash is None:
        return dict.fromkeys(names)
    same = {"$eq": [{"$ifNull": ["$embedding_hash", ""]}, {"$literal": keep_hash}]}
    return {name: {"$cond": [same, f"${name}", None]} for name in names}


class ProfileRepository:
    def __init__(self, db: Db) -> None:
        self._profiles = db[Profile.collection]

    async def get(self, student_id: str) -> Profile | None:
        raw = await self._profiles.find_one({"student_id": student_id})
        return Profile.model_validate(raw) if raw else None

    async def many(self, student_ids: list[str]) -> dict[str, Profile]:
        cursor = self._profiles.find({"student_id": {"$in": student_ids}})
        return {p.student_id: p for p in [Profile.model_validate(raw) async for raw in cursor]}

    async def by_share_code(self, share_code: str) -> Profile | None:
        raw = await self._profiles.find_one({"card.share_code": share_code})
        return Profile.model_validate(raw) if raw else None

    async def confirm(
        self,
        student_id: str,
        fields: ProfileFields,
        card: KaabilCard,
        message_id: str,
        studies: Studies | None = None,
        facts: list[Fact] | None = None,
        text_hash: str | None = None,
    ) -> Profile:
        """`text_hash`: hash of the new fields' embedding text; a stored vector of the same text is kept."""
        previous = await self.get(student_id)
        if previous is not None and previous.last_message_id == message_id:
            return previous
        # The share link stays the same when the student redoes or edits their profile.
        code = previous.card.share_code if previous and previous.card and previous.card.share_code else None
        card = card.model_copy(
            update={"share_code": code or new_share_code(), "verified": False, "verified_on": None}
        )
        extra = facts or []
        facts = previous.facts if previous else []
        if studies is not None and not studies.is_empty():
            facts = merge_study_facts(facts, studies)
        if extra:
            # Confirmed at the read-back (for example age): replace those keys, keep the rest.
            keys = {f.key for f in extra}
            facts = [f for f in facts if f.key not in keys] + extra
        now = utcnow()
        same_message = {"$eq": ["$last_message_id", {"$literal": message_id}]}
        changes: dict[str, Any] = {
            "_id": {"$ifNull": ["$_id", {"$literal": new_id()}]},
            "student_id": {"$literal": student_id},
            "created_at": {"$ifNull": ["$created_at", now]},
            "updated_at": now,
            "fields": {"$literal": fields.model_dump(mode="json")},
            "facts": {"$literal": [f.model_dump(mode="json") for f in facts]},
            "status": "waiting_teacher",
            "card": {"$literal": card.model_dump(mode="json")},
            "verified_by": None,
            "verified_at": None,
            "teacher_note": None,
            **_vector_changes(text_hash),
            "version": {"$add": [{"$ifNull": ["$version", 0]}, 1]},
            "last_message_id": {"$literal": message_id},
        }
        # Another worker may have committed this message after our initial read.
        # Keep every existing field, including teacher verification, on that duplicate.
        changes = {key: {"$cond": [same_message, f"${key}", value]} for key, value in changes.items()}
        raw = await self._profiles.find_one_and_update(
            {"student_id": student_id},
            [{"$set": changes}],
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return Profile.model_validate(raw)

    async def edit(
        self,
        student_id: str,
        fields: ProfileFields,
        card: KaabilCard,
        facts: list[Fact] | None = None,
        text_hash: str | None = None,
    ) -> Profile | None:
        """Student edit: new fields (and facts, if given) and card (same share code), back to the teacher.
        `text_hash`: hash of the new fields' embedding text; a stored vector of the same text is kept."""
        changes: dict[str, Any] = {"fields": {"$literal": fields.model_dump(mode="json")}}
        if facts is not None:
            changes["facts"] = {"$literal": [f.model_dump(mode="json") for f in facts]}
        raw = await self._profiles.find_one_and_update(
            {"student_id": student_id},
            [
                {
                    "$set": {
                        **changes,
                        "card": {
                            "$mergeObjects": [
                                {"$literal": card.model_dump(mode="json")},
                                {"share_code": "$card.share_code", "verified": False, "verified_on": None},
                            ]
                        },
                        "status": "waiting_teacher",
                        "verified_by": None,
                        "verified_at": None,
                        "teacher_note": None,
                        **_vector_changes(text_hash),
                        "version": {"$add": ["$version", 1]},
                        "updated_at": utcnow(),
                    }
                }
            ],
            return_document=ReturnDocument.AFTER,
        )
        return Profile.model_validate(raw) if raw else None

    async def merge_facts(self, student_id: str, facts: list[Fact]) -> Profile | None:
        """Confirmed facts from Plan my path or the facts endpoint: replace those keys, keep the rest.

        Facts are not on the Kaabil Card, so the card and the teacher's check are left as they are.
        """
        current = await self.get(student_id)
        if current is None:
            return None
        keys = {f.key for f in facts}
        merged = [f for f in current.facts if f.key not in keys] + facts
        raw = await self._profiles.find_one_and_update(
            {"student_id": student_id},
            {"$set": {"facts": [f.model_dump(mode="json") for f in merged], "updated_at": utcnow()}},
            return_document=ReturnDocument.AFTER,
        )
        return Profile.model_validate(raw) if raw else None

    async def save_embedding(self, student_id: str, version: int, vector: TextVector) -> bool:
        """Store the profile's vector, only if the profile is still at `version` (not edited since)."""
        result = await self._profiles.update_one(
            {"student_id": student_id, "version": version}, {"$set": vector.fields()}
        )
        return result.matched_count == 1

    async def save_card_text(self, student_id: str, lang: Lang, text: CardText) -> None:
        """Keep the card's words in [lang] so it is translated only once (until the card changes)."""
        await self._profiles.update_one(
            {"student_id": student_id}, {"$set": {f"card_text.{lang}": text.model_dump(mode="json")}}
        )

    async def waiting_for_check(self, student_ids: list[str]) -> list[Profile]:
        """These students' profiles that wait for the teacher's check, oldest first."""
        if not student_ids:
            return []
        cursor = self._profiles.find({"student_id": {"$in": student_ids}, "status": "waiting_teacher"}).sort(
            "updated_at", 1
        )
        return [Profile.model_validate(raw) async for raw in cursor]

    async def teacher_decision(
        self, student_id: str, teacher_id: str, verify: bool, note: str | None
    ) -> Profile | None:
        """The teacher's check of a profile that waits for it; None when it is not waiting
        (already checked, or the student deleted it)."""
        now = utcnow()
        changes: dict[str, Any] = (
            {
                "status": "verified",
                "card.verified": True,
                "card.verified_on": now.date().isoformat(),
                "verified_by": teacher_id,
                "verified_at": now,
                "teacher_note": None,
            }
            if verify
            else {"status": "changes_requested", "teacher_note": note}
        )
        raw = await self._profiles.find_one_and_update(
            {"student_id": student_id, "status": "waiting_teacher"},
            {"$set": {**changes, "updated_at": now}},
            return_document=ReturnDocument.AFTER,
        )
        return Profile.model_validate(raw) if raw else None

    async def delete(self, student_id: str) -> bool:
        result = await self._profiles.delete_one({"student_id": student_id})
        return result.deleted_count == 1
