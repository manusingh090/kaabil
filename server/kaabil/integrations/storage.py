"""File storage: where encrypted file bytes live, and the encryption itself.

`FileStore` is the place for bytes: GridFS locally (`GridFsStore`), a bucket when hosted (later).
It only ever receives bytes already encrypted by `FileCipher` (AES-256-GCM), so neither GridFS nor a
bucket holds a readable copy. What a file is (owner, kind, name) lives in the `files` collection.
"""

from __future__ import annotations

import base64
import binascii
import contextlib
import os
from typing import Any, Protocol

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from gridfs import AsyncGridFSBucket
from gridfs.errors import NoFile
from pymongo.asynchronous.database import AsyncDatabase

BUCKET = "file_blobs"
"""GridFS bucket: collections `file_blobs.files` and `file_blobs.chunks`."""

FORMAT = b"KF1"
NONCE_BYTES = 12


class FileStorageError(Exception):
    """The bytes are missing, or cannot be decrypted with this key (wrong key, or changed bytes)."""


def generate_key() -> str:
    """A new FILE_ENCRYPTION_KEY: 32 random bytes, URL-safe base64."""
    return base64.urlsafe_b64encode(AESGCM.generate_key(bit_length=256)).decode()


def decode_key(value: str) -> bytes:
    """The 32-byte key from FILE_ENCRYPTION_KEY, or ValueError with what is wrong."""
    try:
        key = base64.urlsafe_b64decode(value.strip().encode())
    except (binascii.Error, ValueError) as ex:
        raise ValueError("FILE_ENCRYPTION_KEY is not URL-safe base64") from ex
    if len(key) != 32:
        raise ValueError("FILE_ENCRYPTION_KEY must be 32 bytes (44 base64 characters)")
    return key


class FileCipher:
    """AES-256-GCM with a random nonce per file. The file id is bound in as associated data, so bytes
    copied onto another file's record fail to decrypt instead of showing the wrong file."""

    def __init__(self, key: str) -> None:
        self._aead = AESGCM(decode_key(key))

    def encrypt(self, data: bytes, file_id: str) -> bytes:
        nonce = os.urandom(NONCE_BYTES)
        return FORMAT + nonce + self._aead.encrypt(nonce, data, file_id.encode())

    def decrypt(self, blob: bytes, file_id: str) -> bytes:
        if not blob.startswith(FORMAT) or len(blob) < len(FORMAT) + NONCE_BYTES + 16:
            raise FileStorageError("stored file is not in the expected format")
        nonce = blob[len(FORMAT) : len(FORMAT) + NONCE_BYTES]
        try:
            return self._aead.decrypt(nonce, blob[len(FORMAT) + NONCE_BYTES :], file_id.encode())
        except InvalidTag as ex:
            raise FileStorageError("stored file cannot be decrypted (wrong key or changed bytes)") from ex


class FileStore(Protocol):
    """Somewhere to keep encrypted bytes under a file id."""

    async def put(self, file_id: str, data: bytes) -> None: ...

    async def get(self, file_id: str) -> bytes:
        """The bytes, or FileStorageError when there are none."""
        ...

    async def delete(self, file_id: str) -> None:
        """Remove the bytes; nothing happens when there are none."""
        ...


class GridFsStore:
    """Bytes in MongoDB GridFS (chunks of 255 kB), keyed by the file id."""

    def __init__(self, db: AsyncDatabase[dict[str, Any]], bucket: str = BUCKET) -> None:
        self._bucket = AsyncGridFSBucket(db, bucket_name=bucket)

    async def put(self, file_id: str, data: bytes) -> None:
        await self._bucket.upload_from_stream_with_id(file_id, file_id, data)

    async def get(self, file_id: str) -> bytes:
        try:
            stream = await self._bucket.open_download_stream(file_id)
        except NoFile as ex:
            raise FileStorageError("stored file is missing") from ex
        return await stream.read()

    async def delete(self, file_id: str) -> None:
        with contextlib.suppress(NoFile):
            await self._bucket.delete(file_id)


class MemoryFileStore:
    """Keeps bytes in memory. For tests only."""

    def __init__(self) -> None:
        self.blobs: dict[str, bytes] = {}

    async def put(self, file_id: str, data: bytes) -> None:
        self.blobs[file_id] = data

    async def get(self, file_id: str) -> bytes:
        if file_id not in self.blobs:
            raise FileStorageError("stored file is missing")
        return self.blobs[file_id]

    async def delete(self, file_id: str) -> None:
        self.blobs.pop(file_id, None)
