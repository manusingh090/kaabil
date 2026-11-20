"""Find money outside the chat: read the latest check, list the schemes, open one scheme."""

from __future__ import annotations

from kaabil.core.http import ApiError
from kaabil.dto.money import EligibilityOut, SchemeSummaryOut
from kaabil.repositories.mongo import Db
from kaabil.repositories.scheme_repository import SchemeRepository
from kaabil.shared.schemes import SchemeEntry


class EligibilityService:
    def __init__(self, schemes: SchemeRepository) -> None:
        self._schemes = schemes

    async def latest(self, student_id: str) -> EligibilityOut:
        check = await self._schemes.latest(student_id)
        if check is None:
            raise ApiError(404, "eligibility_not_found", "Tap Find money in the chat first")
        return EligibilityOut(
            lang=check.lang, summary=check.summary, results=check.results, updated_at=check.updated_at
        )

    async def schemes(self) -> list[SchemeSummaryOut]:
        return [
            SchemeSummaryOut(
                id=s.id,
                name=s.name,
                short_name=s.short_name,
                level=s.level,
                state=s.state,
                summary=s.summary,
                benefit=s.benefit,
                amounts=s.amounts,
                deadline=s.deadline,
                apply_url=s.apply_url,
            )
            for s in await self._schemes.catalogue()
        ]

    async def scheme(self, scheme_id: str) -> SchemeEntry:
        entry = await self._schemes.get(scheme_id)
        if entry is None:
            raise ApiError(404, "scheme_not_found", "No scheme with this id")
        return entry


def make_eligibility_service(db: Db) -> EligibilityService:
    return EligibilityService(SchemeRepository(db))
