import asyncio
from collections.abc import Awaitable, Callable

import pytest
from pymongo.errors import DuplicateKeyError

from kaabil.models import User
from kaabil.repositories.mongo import Db, connect, ensure_indexes, new_id
from kaabil.repositories.user_repository import UserRepository
from tests.conftest import MONGO_URL


def with_db[T](db_name: str, work: Callable[[Db], Awaitable[T]]) -> T:
    async def run() -> T:
        client = connect(MONGO_URL)
        try:
            db = client[db_name]
            await ensure_indexes(db)
            return await work(db)
        finally:
            await client.close()

    return asyncio.run(run())


def student(phone_hash: str = "a" * 64) -> User:
    return User.model_validate(
        {"_id": new_id(), "role": "student", "phone_hash": phone_hash, "phone_last4": "3210"}
    )


def test_insert_find_and_update(mongo_db_name: str) -> None:
    async def work(db: Db) -> tuple[User | None, User | None, User | None]:
        repo = UserRepository(db)
        user = await repo.insert(student())
        by_id = await repo.get(user.id)
        by_phone = await repo.by_phone_hash("a" * 64)
        updated = await repo.update(user.id, {"name": "Rahul", "lang": "mr"})
        return by_id, by_phone, updated

    by_id, by_phone, updated = with_db(mongo_db_name, work)
    assert by_id is not None and by_phone is not None and by_id.id == by_phone.id
    assert updated is not None and (updated.name, updated.lang) == ("Rahul", "mr")
    assert updated.updated_at >= by_id.updated_at
    assert updated.created_at.tzinfo is not None


def test_one_account_per_phone(mongo_db_name: str) -> None:
    async def work(db: Db) -> None:
        repo = UserRepository(db)
        await repo.insert(student())
        await repo.insert(student())

    with pytest.raises(DuplicateKeyError):
        with_db(mongo_db_name, work)


def test_seeding_sets_the_role_of_an_existing_phone(mongo_db_name: str) -> None:
    async def work(db: Db) -> tuple[User, User]:
        repo = UserRepository(db)
        first = await repo.insert(student("b" * 64))
        teacher = User.model_validate(
            {
                "_id": new_id(),
                "role": "teacher",
                "phone_hash": "b" * 64,
                "phone_last4": "0001",
                "name": "Sunita",
            }
        )
        return first, await repo.upsert_by_phone_hash(teacher)

    first, seeded = with_db(mongo_db_name, work)
    assert seeded.id == first.id
    assert (seeded.role, seeded.name) == ("teacher", "Sunita")
