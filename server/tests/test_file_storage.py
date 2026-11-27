"""Encrypted file storage: checks, encryption at rest, owner checks and "delete my data"."""

import asyncio
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest

from kaabil.core.config import Settings, load_settings
from kaabil.core.http import ApiError
from kaabil.integrations.storage import (
    FileCipher,
    FileStorageError,
    GridFsStore,
    MemoryFileStore,
    decode_key,
    generate_key,
)
from kaabil.repositories.mongo import Db, connect, ensure_indexes, new_id
from kaabil.services.file_service import FileService, make_file_service
from kaabil.shared.files import MB, clean_file_name, normalise_content_type, sniff
from tests.conftest import MONGO_URL

PDF = b"%PDF-1.7\n" + b"secret marksheet: Rahul 85 percent\n" * 20
JPEG = b"\xff\xd8\xff\xe0" + b"photo" * 50
OWNER = new_id()
OTHER = new_id()


def settings(key: str | None = None) -> Settings:
    return load_settings({"FILE_ENCRYPTION_KEY": key or generate_key()})


def with_files[T](db_name: str, work: Callable[[FileService, Db], Awaitable[T]], key: str | None = None) -> T:
    async def run() -> T:
        client = connect(MONGO_URL)
        try:
            db = client[db_name]
            await ensure_indexes(db)
            return await work(make_file_service(db, settings(key)), db)
        finally:
            await client.close()

    return asyncio.run(run())


@contextmanager
def raises_code(code: str) -> Iterator[None]:
    with pytest.raises(ApiError) as caught:
        yield
    assert caught.value.code == code


# ------------------------------------------------------------ no database


def test_cipher_round_trip_hides_plaintext_and_binds_the_id() -> None:
    cipher = FileCipher(generate_key())
    blob = cipher.encrypt(PDF, "file-1")
    assert b"Rahul" not in blob and blob != PDF
    assert cipher.decrypt(blob, "file-1") == PDF
    assert cipher.encrypt(PDF, "file-1") != blob  # a new nonce every time
    with pytest.raises(FileStorageError):
        cipher.decrypt(blob, "file-2")  # bytes moved onto another record
    with pytest.raises(FileStorageError):
        FileCipher(generate_key()).decrypt(blob, "file-1")  # another key
    tampered = blob[:-1] + bytes([blob[-1] ^ 1])
    with pytest.raises(FileStorageError):
        cipher.decrypt(tampered, "file-1")


def test_key_setting_is_checked() -> None:
    assert len(decode_key(generate_key())) == 32
    with pytest.raises(ValueError, match="32 bytes"):
        load_settings({"FILE_ENCRYPTION_KEY": "c2hvcnQ="})
    with pytest.raises(RuntimeError, match="FILE_ENCRYPTION_KEY"):
        load_settings({"ENV": "prod", "JWT_SECRET": "x" * 40, "PHONE_SALT": "real", "DEV_OTP": ""})
    prod = load_settings(
        {
            "ENV": "prod",
            "JWT_SECRET": "x" * 40,
            "PHONE_SALT": "real",
            "DEV_OTP": "",
            "FILE_ENCRYPTION_KEY": generate_key(),
        }
    )
    assert prod.file_encryption_key and prod.file_encryption_key not in repr(prod)


def test_content_type_checks() -> None:
    assert normalise_content_type("Image/JPG; q=1") == "image/jpeg"
    assert sniff(PDF) == "application/pdf"
    assert sniff(JPEG) == "image/jpeg"
    assert sniff(b"RIFF\x00\x00\x00\x00WAVEfmt ") == "audio/wav"
    assert sniff(b"MZ\x90\x00") is None
    assert clean_file_name("../../etc/pass\x00wd") == "passwd"
    assert clean_file_name("C:\\forms\\.hidden.pdf") == "hidden.pdf"
    assert clean_file_name("///") == "file"


@pytest.mark.parametrize(
    ("kind", "content_type", "data", "code"),
    [
        ("form", "application/pdf", b"", "empty_file"),
        ("form", "application/pdf", b"%PDF-" + b"x" * (5 * MB), "file_too_large"),
        ("form", "image/jpeg", JPEG, "unsupported_file_type"),
        ("voice_note", "application/pdf", PDF, "unsupported_file_type"),
        ("document", "application/pdf", JPEG, "file_type_mismatch"),
        ("document", "image/png", b"MZ\x90\x00 an exe", "file_type_mismatch"),
    ],
)
def test_size_and_type_limits(kind: Any, content_type: str, data: bytes, code: str) -> None:
    service = FileService.__new__(FileService)
    with raises_code(code):
        service.check(kind, content_type, data)


def test_memory_store_service_round_trip_without_database() -> None:
    store = MemoryFileStore()

    class Repo:
        def __init__(self) -> None:
            self.files: dict[str, Any] = {}

        async def insert(self, file: Any) -> None:
            self.files[file.id] = file

        async def get(self, file_id: str) -> Any:
            return self.files.get(file_id)

    service = FileService(Repo(), store, FileCipher(generate_key()))  # type: ignore[arg-type]

    async def work() -> None:
        saved = await service.save(OWNER, "document", "mark.pdf", "application/pdf", PDF)
        assert PDF not in store.blobs[saved.id]
        _, data = await service.read(OWNER, saved.id)
        assert data == PDF

    asyncio.run(work())


def test_storage_is_off_without_a_key() -> None:
    service = FileService(None, MemoryFileStore(), None)  # type: ignore[arg-type]
    with raises_code("file_storage_off"):
        asyncio.run(service.save(OWNER, "form", "f.pdf", "application/pdf", PDF))


# ------------------------------------------------------------ MongoDB (GridFS)


def test_gridfs_round_trip_is_encrypted_at_rest(mongo_db_name: str) -> None:
    async def work(files: FileService, db: Db) -> None:
        saved = await files.save(OWNER, "document", "../marksheet.pdf", "application/pdf", PDF)
        assert saved.name == "marksheet.pdf" and saved.size == len(PDF) and saved.kind == "document"
        chunks = [c["data"] async for c in db["file_blobs.chunks"].find({"files_id": saved.id})]
        stored = b"".join(chunks)
        assert stored and b"Rahul" not in stored and b"%PDF" not in stored
        meta = await db["files"].find_one({"_id": saved.id})
        assert meta is not None and meta["owner_id"] == OWNER and meta["encryption"] == "aes-256-gcm"
        info, data = await files.read(OWNER, saved.id)
        assert data == PDF and info.sha256 == saved.sha256
        assert [f.id for f in await files.for_owner(OWNER, "document")] == [saved.id]
        assert await files.for_owner(OWNER, "form") == []

    with_files(mongo_db_name, work)


def test_owner_checks(mongo_db_name: str) -> None:
    async def work(files: FileService, _: Db) -> None:
        saved = await files.save(OWNER, "proof_photo", "p.jpg", "image/jpg", JPEG)
        for call in (files.read(OTHER, saved.id), files.delete(OTHER, saved.id), files.info(OTHER, saved.id)):
            with raises_code("file_not_found"):
                await call
        with raises_code("file_not_found"):
            await files.read(OWNER, new_id())
        info, data = await files.read(OWNER, saved.id)  # still there after the attempts
        assert info.id == saved.id
        assert data == JPEG

    with_files(mongo_db_name, work)


def test_delete_and_delete_owner(mongo_db_name: str) -> None:
    async def work(files: FileService, db: Db) -> None:
        a = await files.save(OWNER, "document", "a.pdf", "application/pdf", PDF)
        b = await files.save(OWNER, "form", "b.pdf", "application/pdf", PDF)
        c = await files.save(OWNER, "proof_photo", "c.jpg", "image/jpeg", JPEG)
        keep = await files.save(OTHER, "document", "d.pdf", "application/pdf", PDF)

        await files.delete(OWNER, a.id)
        with raises_code("file_not_found"):
            await files.read(OWNER, a.id)
        assert await db["file_blobs.files"].count_documents({"_id": a.id}) == 0

        assert await files.delete_owner(OWNER) == 2
        assert await files.for_owner(OWNER) == []
        for gone in (b.id, c.id):
            assert await db["file_blobs.files"].count_documents({"_id": gone}) == 0
            assert await db["file_blobs.chunks"].count_documents({"files_id": gone}) == 0
        assert (await files.read(OTHER, keep.id))[1] == PDF
        assert await files.delete_owner(OWNER) == 0  # safe to repeat

    with_files(mongo_db_name, work)


def test_wrong_key_or_changed_bytes_cannot_be_read(mongo_db_name: str) -> None:
    first_key = generate_key()

    async def save(files: FileService, _: Db) -> str:
        return (await files.save(OWNER, "document", "a.pdf", "application/pdf", PDF)).id

    file_id = with_files(mongo_db_name, save, key=first_key)

    async def read_with_other_key(files: FileService, _: Db) -> None:
        with raises_code("file_unreadable"):
            await files.read(OWNER, file_id)

    with_files(mongo_db_name, read_with_other_key)

    async def swap_bytes(files: FileService, db: Db) -> None:
        other = await files.save(OWNER, "document", "b.pdf", "application/pdf", PDF)
        store = GridFsStore(db)
        await store.delete(file_id)
        await store.put(file_id, await store.get(other.id))  # another file's bytes under this id
        with raises_code("file_unreadable"):
            await files.read(OWNER, file_id)

    with_files(mongo_db_name, swap_bytes, key=first_key)
