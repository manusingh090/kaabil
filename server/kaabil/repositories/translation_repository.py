import contextlib
from collections.abc import Iterable

from pymongo.errors import BulkWriteError

from kaabil.models.translations import TextTranslation
from kaabil.repositories.mongo import Db, to_mongo


class TranslationRepository:
    def __init__(self, db: Db) -> None:
        self.rows = db[TextTranslation.collection]

    async def get_many(self, ids: Iterable[str]) -> dict[str, str]:
        wanted = list(set(ids))
        if not wanted:
            return {}
        return {r["_id"]: r["text"] async for r in self.rows.find({"_id": {"$in": wanted}}, {"text": 1})}

    async def save_many(self, rows: list[TextTranslation]) -> None:
        if not rows:
            return
        # another request may have saved the same text first; theirs is as good
        with contextlib.suppress(BulkWriteError):
            await self.rows.insert_many([to_mongo(r) for r in rows], ordered=False)
