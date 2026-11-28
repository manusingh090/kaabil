"""The only code that reads or writes `form_details`, `documents` and `forms`."""

from __future__ import annotations

from typing import Any

from pymongo import ReturnDocument

from kaabil.models import FormDetails, FormDoc, StudentDocument
from kaabil.repositories.mongo import Db, new_id, to_mongo
from kaabil.shared.common import utcnow
from kaabil.shared.forms import DetailKey


class FormRepository:
    def __init__(self, db: Db) -> None:
        self._details = db[FormDetails.collection]
        self._documents = db[StudentDocument.collection]
        self._forms = db[FormDoc.collection]

    # ------------------------------------------------------------ details

    async def details(self, student_id: str) -> dict[DetailKey, str]:
        raw = await self._details.find_one({"student_id": student_id})
        return FormDetails.model_validate(raw).values if raw else {}

    async def save_details(self, student_id: str, values: dict[DetailKey, str]) -> dict[DetailKey, str]:
        """Set these details (an empty string removes one); others stay."""
        now = utcnow()
        sets = {f"values.{k}": v for k, v in values.items() if v}
        unsets = {f"values.{k}": "" for k, v in values.items() if not v}
        update: dict[str, Any] = {
            "$set": sets | {"updated_at": now},
            "$setOnInsert": {"_id": new_id(), "created_at": now},
        }
        if unsets:
            update["$unset"] = unsets
        raw = await self._details.find_one_and_update(
            {"student_id": student_id}, update, upsert=True, return_document=ReturnDocument.AFTER
        )
        return FormDetails.model_validate(raw).values

    # ------------------------------------------------------------ documents

    async def add_document(self, document: StudentDocument) -> None:
        await self._documents.insert_one(to_mongo(document))

    async def documents(self, student_id: str) -> list[StudentDocument]:
        cursor = self._documents.find({"student_id": student_id}).sort("created_at", -1)
        return [StudentDocument.model_validate(raw) async for raw in cursor]

    async def document(self, student_id: str, document_id: str) -> StudentDocument | None:
        raw = await self._documents.find_one({"_id": document_id, "student_id": student_id})
        return StudentDocument.model_validate(raw) if raw else None

    async def delete_document(self, student_id: str, document_id: str) -> bool:
        result = await self._documents.delete_one({"_id": document_id, "student_id": student_id})
        await self._forms.update_many(
            {"student_id": student_id, "document_ids": document_id}, {"$pull": {"document_ids": document_id}}
        )
        return result.deleted_count == 1

    # ------------------------------------------------------------ forms

    async def add_form(self, form: FormDoc) -> None:
        await self._forms.insert_one(to_mongo(form))

    async def forms(self, student_id: str) -> list[FormDoc]:
        cursor = self._forms.find({"student_id": student_id}).sort("created_at", -1)
        return [FormDoc.model_validate(raw) async for raw in cursor]

    async def form(self, student_id: str, form_id: str) -> FormDoc | None:
        raw = await self._forms.find_one({"_id": form_id, "student_id": student_id})
        return FormDoc.model_validate(raw) if raw else None

    async def update_form(self, student_id: str, form_id: str, changes: dict[str, Any]) -> FormDoc | None:
        raw = await self._forms.find_one_and_update(
            {"_id": form_id, "student_id": student_id},
            {"$set": changes | {"updated_at": utcnow()}},
            return_document=ReturnDocument.AFTER,
        )
        return FormDoc.model_validate(raw) if raw else None

    async def delete_form(self, student_id: str, form_id: str) -> bool:
        return (await self._forms.delete_one({"_id": form_id, "student_id": student_id})).deleted_count == 1

    async def forget(self, student_id: str) -> None:
        """Part of deleting a profile. The files themselves go through the file service."""
        await self._details.delete_many({"student_id": student_id})
        await self._documents.delete_many({"student_id": student_id})
        await self._forms.delete_many({"student_id": student_id})
