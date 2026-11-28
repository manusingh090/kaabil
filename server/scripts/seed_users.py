"""Give phone numbers their role, so that phone logs in as a teacher, partner, mentor or admin.

    uv run --env-file .env python -m scripts.seed_users scripts/seed_users.example.json

The file is a JSON list of {"phone", "role", "name", "partner_type"?}. A phone that already has an
account keeps its id and gets the new role and name. Any other phone that logs in becomes a student.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Literal

from pydantic import Field, TypeAdapter

from kaabil.core.config import load_settings
from kaabil.models import User
from kaabil.repositories.mongo import connect, ensure_indexes, new_id
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.auth_service import hash_phone
from kaabil.shared.common import Model, PartnerType, PhoneE164


class SeedUser(Model):
    phone: PhoneE164
    role: Literal["student", "teacher", "partner", "mentor", "admin"]
    name: str = Field("", max_length=80)
    partner_type: PartnerType | None = None


async def seed(path: Path) -> int:
    rows = TypeAdapter(list[SeedUser]).validate_python(json.loads(path.read_text(encoding="utf-8")))
    settings = load_settings()
    client = connect(settings.mongo_url)
    try:
        db = client[settings.mongo_db]
        await ensure_indexes(db)
        users = UserRepository(db)
        for row in rows:
            user = await users.upsert_by_phone_hash(
                User.model_validate(
                    {
                        "_id": new_id(),
                        "role": row.role,
                        "name": row.name,
                        "partner_type": row.partner_type,
                        "phone_hash": hash_phone(row.phone, settings.phone_salt),
                        "phone_last4": row.phone[-4:],
                        "phone": row.phone,
                    }
                )
            )
            print(f"  {user.role:8} ...{user.phone_last4}  {user.name}")
    finally:
        await client.close()
    print(f"{len(rows)} accounts ready in {settings.mongo_db}")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    return asyncio.run(seed(Path(argv[0])))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
