"""The only code that reads or writes `files` (what each stored file is; its bytes are in the file store)."""

from __future__ import annotations

from typing import Any

from kaabil.models import StoredFile
from kaabil.repositories.mongo import Db, to_mongo
from kaabil.shared.files import FileKind


class FileRepository:
    def __init__(self, db: Db) -> None:
        self._files = db[StoredFile.collection]

    async def insert(self, file: StoredFile) -> None:
        await self._files.insert_one(to_mongo(file))

    async def get(self, file_id: str) -> StoredFile | None:
        raw = await self._files.find_one({"_id": file_id})
        return StoredFile.model_validate(raw) if raw else None

    async def for_owner(self, owner_id: str, kind: FileKind | None = None) -> list[StoredFile]:
        query: dict[str, Any] = {"owner_id": owner_id}
        if kind is not None:
            query["kind"] = kind
        cursor = self._files.find(query).sort("created_at", -1)
        return [StoredFile.model_validate(raw) async for raw in cursor]

    async def ids_for_owner(self, owner_id: str) -> list[str]:
        return [raw["_id"] async for raw in self._files.find({"owner_id": owner_id}, {"_id": 1})]

    async def delete(self, file_id: str) -> bool:
        return (await self._files.delete_one({"_id": file_id})).deleted_count == 1
