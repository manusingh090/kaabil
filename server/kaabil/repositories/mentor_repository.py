"""Organisations, mentors, cohorts and their members, openings, endorsements and referrals."""

from __future__ import annotations

from typing import Any

from pymongo import ReplaceOne, ReturnDocument

from kaabil.models import Cohort, CohortMember, Endorsement, Mentor, Opening, Organisation, Referral
from kaabil.repositories.mongo import Db, new_id, to_mongo
from kaabil.shared.common import utcnow
from kaabil.shared.geo import GeoPoint
from kaabil.shared.mentors import MemberStatus, ReferralStatus


class MentorRepository:
    def __init__(self, db: Db) -> None:
        self._orgs = db[Organisation.collection]
        self._mentors = db[Mentor.collection]
        self._cohorts = db[Cohort.collection]
        self._members = db[CohortMember.collection]
        self._openings = db[Opening.collection]
        self._endorsements = db[Endorsement.collection]
        self._referrals = db[Referral.collection]

    # ------------------------------------------------------------ seeding (catalogue-like data)

    async def upsert_organisations(self, orgs: list[Organisation]) -> None:
        if orgs:
            await self._orgs.bulk_write([ReplaceOne({"_id": o.id}, to_mongo(o), upsert=True) for o in orgs])

    async def upsert_mentors(self, mentors: list[Mentor]) -> None:
        if mentors:
            await self._mentors.bulk_write(
                [ReplaceOne({"_id": m.id}, to_mongo(m), upsert=True) for m in mentors]
            )

    async def upsert_openings(self, openings: list[Opening]) -> None:
        if openings:
            docs = [o.model_dump(by_alias=True, mode="json") | {"updated_at": utcnow()} for o in openings]
            await self._openings.bulk_write([ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in docs])

    # ------------------------------------------------------------ organisations and mentors

    async def organisation(self, org_id: str) -> Organisation | None:
        raw = await self._orgs.find_one({"_id": org_id})
        return Organisation.model_validate(raw) if raw else None

    async def organisations(self, ids: list[str]) -> dict[str, Organisation]:
        return {
            raw["_id"]: Organisation.model_validate(raw)
            async for raw in self._orgs.find({"_id": {"$in": ids}})
        }

    async def mentor(self, mentor_id: str) -> Mentor | None:
        raw = await self._mentors.find_one({"_id": mentor_id})
        return Mentor.model_validate(raw) if raw else None

    async def mentors(self, ids: list[str]) -> dict[str, Mentor]:
        return {
            raw["_id"]: Mentor.model_validate(raw) async for raw in self._mentors.find({"_id": {"$in": ids}})
        }

    async def mentors_near(
        self, point: GeoPoint, radius_km: float, limit: int = 100
    ) -> list[tuple[Mentor, float]]:
        """Active mentors whose area centre is within the radius, nearest first, with the distance in km."""
        pipeline: list[dict[str, Any]] = [
            {
                "$geoNear": {
                    "near": point.model_dump(),
                    "distanceField": "_km",
                    "distanceMultiplier": 0.001,
                    "maxDistance": radius_km * 1000,
                    "query": {"active": True},
                    "spherical": True,
                }
            },
            {"$limit": limit},
        ]
        out = []
        async for raw in await self._mentors.aggregate(pipeline):
            km = float(raw.pop("_km"))
            out.append((Mentor.model_validate(raw), km))
        return out

    # ------------------------------------------------------------ cohorts

    async def insert_cohort(self, cohort: Cohort) -> Cohort:
        await self._cohorts.insert_one(to_mongo(cohort))
        return cohort

    async def cohort(self, cohort_id: str) -> Cohort | None:
        raw = await self._cohorts.find_one({"_id": cohort_id})
        return Cohort.model_validate(raw) if raw else None

    async def cohorts(self, query: dict[str, Any] | None = None) -> list[Cohort]:
        return [
            Cohort.model_validate(raw) async for raw in self._cohorts.find(query or {}).sort("created_at", 1)
        ]

    async def update_cohort(self, cohort_id: str, changes: dict[str, Any]) -> Cohort | None:
        raw = await self._cohorts.find_one_and_update(
            {"_id": cohort_id},
            {"$set": changes | {"updated_at": utcnow()}},
            return_document=ReturnDocument.AFTER,
        )
        return Cohort.model_validate(raw) if raw else None

    async def cohort_by_name(self, mentor_id: str, name: str) -> Cohort | None:
        raw = await self._cohorts.find_one({"mentor_id": mentor_id, "name": name})
        return Cohort.model_validate(raw) if raw else None

    # ------------------------------------------------------------ members

    async def set_member(self, cohort_id: str, student_id: str, status: MemberStatus) -> CohortMember:
        now = utcnow()
        raw = await self._members.find_one_and_update(
            {"cohort_id": cohort_id, "student_id": student_id},
            {
                "$set": {"status": status, "updated_at": now},
                "$setOnInsert": {"_id": new_id(), "created_at": now},
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return CohortMember.model_validate(raw)

    async def member(self, cohort_id: str, student_id: str) -> CohortMember | None:
        raw = await self._members.find_one({"cohort_id": cohort_id, "student_id": student_id})
        return CohortMember.model_validate(raw) if raw else None

    async def members(self, cohort_id: str, status: MemberStatus | None = None) -> list[CohortMember]:
        query: dict[str, Any] = {"cohort_id": cohort_id}
        if status:
            query["status"] = status
        return [CohortMember.model_validate(r) async for r in self._members.find(query).sort("created_at", 1)]

    async def memberships(self, student_id: str) -> list[CohortMember]:
        return [CohortMember.model_validate(r) async for r in self._members.find({"student_id": student_id})]

    async def count_members(self, cohort_id: str) -> int:
        return await self._members.count_documents({"cohort_id": cohort_id, "status": "member"})

    async def mentors_of(self, student_id: str) -> list[str]:
        """Mentor ids of the cohorts this student is a member of, the first one joined first (no repeats).

        The first is the student's main mentor: they sign the student's Village Missions."""
        cursor = self._members.find({"student_id": student_id, "status": "member"}).sort("created_at", 1)
        cohort_ids = [raw["cohort_id"] async for raw in cursor]
        if not cohort_ids:
            return []
        by_id = {
            raw["_id"]: raw["mentor_id"]
            async for raw in self._cohorts.find({"_id": {"$in": cohort_ids}}, {"mentor_id": 1})
        }
        found: list[str] = []
        for cohort_id in cohort_ids:
            mentor_id = by_id.get(cohort_id)
            if mentor_id and mentor_id not in found:
                found.append(mentor_id)
        return found

    async def mentees_of(self, mentor_id: str) -> list[str]:
        """Student ids who are members of any of this mentor's cohorts (no repeats)."""
        cohort_ids = [raw["_id"] async for raw in self._cohorts.find({"mentor_id": mentor_id}, {"_id": 1})]
        if not cohort_ids:
            return []
        ids = await self._members.distinct(
            "student_id", {"cohort_id": {"$in": cohort_ids}, "status": "member"}
        )
        return [str(i) for i in ids]

    async def is_mentee(self, mentor_id: str, student_id: str) -> bool:
        return student_id in await self.mentees_of(mentor_id)

    # ------------------------------------------------------------ openings, endorsements, referrals

    async def openings(self, career_ids: list[str] | None = None) -> list[Opening]:
        query: dict[str, Any] = {"career_ids": {"$in": career_ids}} if career_ids else {}
        return [Opening.model_validate(r) async for r in self._openings.find(query).sort("_id", 1)]

    async def opening(self, opening_id: str) -> Opening | None:
        raw = await self._openings.find_one({"_id": opening_id})
        return Opening.model_validate(raw) if raw else None

    async def endorse(self, mentor_id: str, student_id: str, skill: str, note: str) -> Endorsement:
        now = utcnow()
        raw = await self._endorsements.find_one_and_update(
            {"student_id": student_id, "mentor_id": mentor_id, "skill": skill},
            {"$set": {"note": note, "updated_at": now}, "$setOnInsert": {"_id": new_id(), "created_at": now}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return Endorsement.model_validate(raw)

    async def endorsements(self, student_id: str) -> list[Endorsement]:
        cursor = self._endorsements.find({"student_id": student_id}).sort("created_at", 1)
        return [Endorsement.model_validate(r) async for r in cursor]

    async def insert_referral(self, referral: Referral) -> Referral:
        await self._referrals.insert_one(to_mongo(referral))
        return referral

    async def same_referral(
        self, mentor_id: str, student_id: str, opening_id: str | None, employer_job_id: str | None
    ) -> Referral | None:
        raw = await self._referrals.find_one(
            {
                "mentor_id": mentor_id,
                "student_id": student_id,
                "opening_id": opening_id,
                "employer_job_id": employer_job_id,
            }
        )
        return Referral.model_validate(raw) if raw else None

    async def referral(self, referral_id: str) -> Referral | None:
        raw = await self._referrals.find_one({"_id": referral_id})
        return Referral.model_validate(raw) if raw else None

    async def referrals(
        self, *, mentor_id: str | None = None, student_id: str | None = None
    ) -> list[Referral]:
        query = {k: v for k, v in (("mentor_id", mentor_id), ("student_id", student_id)) if v}
        return [Referral.model_validate(r) async for r in self._referrals.find(query).sort("created_at", -1)]

    async def set_referral_status(self, referral_id: str, status: ReferralStatus) -> Referral | None:
        raw = await self._referrals.find_one_and_update(
            {"_id": referral_id},
            {"$set": {"status": status, "updated_at": utcnow()}},
            return_document=ReturnDocument.AFTER,
        )
        return Referral.model_validate(raw) if raw else None

    async def delete_student(self, student_id: str) -> None:
        """Part of deleting a profile: memberships, endorsements and referrals go with it."""
        for col in (self._members, self._endorsements, self._referrals):
            await col.delete_many({"student_id": student_id})
