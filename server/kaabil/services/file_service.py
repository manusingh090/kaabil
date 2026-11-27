"""Stored files: checks, encryption, owner checks and "delete my data". No endpoints use it yet
(forms and documents come later); they will call these methods and pass the errors through.

A file's bytes are encrypted before they reach the file store; what the file is goes in `files`.
"""

from __future__ import annotations

import hashlib
import logging

from kaabil.core.config import Settings
from kaabil.core.http import ApiError
from kaabil.integrations.storage import FileCipher, FileStorageError, FileStore, GridFsStore
from kaabil.models import StoredFile
from kaabil.repositories.file_repository import FileRepository
from kaabil.repositories.mongo import Db, new_id
from kaabil.shared.files import FILE_RULES, FileKind, clean_file_name, normalise_content_type, sniff

log = logging.getLogger(__name__)


class FileService:
    def __init__(self, files: FileRepository, store: FileStore, cipher: FileCipher | None) -> None:
        self._files = files
        self._store = store
        self._cipher = cipher

    def _need_cipher(self) -> FileCipher:
        if self._cipher is None:
            raise ApiError(503, "file_storage_off", "File storage is off: FILE_ENCRYPTION_KEY is not set")
        return self._cipher

    @staticmethod
    def check(kind: FileKind, content_type: str, data: bytes) -> str:
        """The normalised content type, or an ApiError saying what is wrong with the file."""
        rule = FILE_RULES[kind]
        declared = normalise_content_type(content_type)
        if not data:
            raise ApiError(400, "empty_file", "The file is empty")
        if len(data) > rule.max_bytes:
            limit = rule.max_bytes // (1024 * 1024)
            raise ApiError(413, "file_too_large", f"The file is larger than {limit} MB")
        if declared not in rule.content_types:
            raise ApiError(415, "unsupported_file_type", f"A {kind} cannot be {declared or 'this type'}")
        if sniff(data) != declared:
            raise ApiError(415, "file_type_mismatch", f"The file's contents are not {declared}")
        return declared

    async def save(
        self, owner_id: str, kind: FileKind, name: str, content_type: str, data: bytes
    ) -> StoredFile:
        """Check, encrypt and store a file for its owner."""
        cipher = self._need_cipher()
        content_type = self.check(kind, content_type, data)
        file = StoredFile.model_validate(
            {
                "_id": new_id(),
                "owner_id": owner_id,
                "kind": kind,
                "name": clean_file_name(name),
                "content_type": content_type,
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
        await self._store.put(file.id, cipher.encrypt(data, file.id))
        try:
            await self._files.insert(file)
        except BaseException:
            await self._store.delete(file.id)
            raise
        return file

    async def _owned(self, owner_id: str, file_id: str) -> StoredFile:
        file = await self._files.get(file_id)
        if file is None or file.owner_id != owner_id:
            raise ApiError(404, "file_not_found", "No such file")  # the same answer for someone else's
        return file

    async def info(self, owner_id: str, file_id: str) -> StoredFile:
        return await self._owned(owner_id, file_id)

    async def read(self, owner_id: str, file_id: str) -> tuple[StoredFile, bytes]:
        """The file and its plain bytes, for its owner only."""
        cipher = self._need_cipher()
        file = await self._owned(owner_id, file_id)
        try:
            data = cipher.decrypt(await self._store.get(file.id), file.id)
        except FileStorageError as ex:
            log.error("file %s cannot be read: %s", file.id, ex)
            raise ApiError(500, "file_unreadable", "The file cannot be read") from ex
        if hashlib.sha256(data).hexdigest() != file.sha256:
            log.error("file %s does not match its hash", file.id)
            raise ApiError(500, "file_unreadable", "The file cannot be read")
        return file, data

    async def for_owner(self, owner_id: str, kind: FileKind | None = None) -> list[StoredFile]:
        return await self._files.for_owner(owner_id, kind)

    async def delete(self, owner_id: str, file_id: str) -> None:
        file = await self._owned(owner_id, file_id)
        await self._store.delete(file.id)
        await self._files.delete(file.id)

    async def delete_owner(self, owner_id: str) -> int:
        """Delete every file of this person ("delete my data"). Bytes go before the record, so a
        failure part way leaves records to retry with, never bytes nobody can find."""
        count = 0
        for file_id in await self._files.ids_for_owner(owner_id):
            await self._store.delete(file_id)
            count += await self._files.delete(file_id)
        return count


def make_file_service(db: Db, settings: Settings, store: FileStore | None = None) -> FileService:
    """GridFS in the same database unless another store is given. Without FILE_ENCRYPTION_KEY,
    saving and reading answer `file_storage_off`; deleting still works."""
    cipher = FileCipher(settings.file_encryption_key) if settings.file_encryption_key else None
    return FileService(FileRepository(db), store or GridFsStore(db), cipher)
