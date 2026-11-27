"""Load the demo mentor network: organisations, mentors (each with a login and one cohort), openings
and a few demo students in cohorts. Used by scripts/seed_mentors.py and the tests. Safe to re-run:
people are matched by phone, cohorts by mentor and name, organisations and openings by id."""

from __future__ import annotations

from datetime import date

from pydantic import Field, HttpUrl

from kaabil.dto.mentors import CohortIn
from kaabil.models import Mentor, Opening, Organisation, User
from kaabil.repositories.conversation_repository import ConversationRepository
from kaabil.repositories.mentor_repository import MentorRepository
from kaabil.repositories.mongo import Db, new_id
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.auth_service import hash_phone
from kaabil.services.mentor_service import new_cohort
from kaabil.shared.common import Lang, Model, PhoneE164, Slug
from kaabil.shared.geo import GeoPoint
from kaabil.shared.mentors import OpeningKind, OrganisationKind, hindi


class OrgIn(Model):
    id: Slug
    name: str
    kind: OrganisationKind
    district: str | None = None
    state: str | None = None
    about: str = ""


class CohortSeed(Model):
    name: str
    about: str = ""
    open: bool = True


class MentorIn(Model):
    phone: PhoneE164
    name: str
    organisation: Slug
    title: str
    career_ids: list[Slug] = Field(default_factory=list)
    languages: list[Lang] = Field(default_factory=hindi)
    district: str | None = None
    state: str | None = None
    lat: float | None = None
    lon: float | None = None
    help: str = ""
    cohort: CohortSeed | None = None


class OpeningIn(Model):
    id: Slug
    organisation: Slug
    title: str
    kind: OpeningKind
    district: str | None = None
    state: str | None = None
    career_ids: list[Slug] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    about: str = ""
    link: HttpUrl | None = None
    open_until: date | None = None


class StudentIn(Model):
    phone: PhoneE164
    name: str
    lang: Lang = "hi"
    cohort_of: PhoneE164 = Field(description="The mentor whose cohort they are in")


class MentorNetwork(Model):
    comment: str | None = Field(None, alias="_comment")
    organisations: list[OrgIn]
    mentors: list[MentorIn]
    openings: list[OpeningIn] = Field(default_factory=list)
    students: list[StudentIn] = Field(default_factory=list)


async def _user(users: UserRepository, salt: str, phone: str, role: str, name: str, lang: Lang) -> User:
    return await users.upsert_by_phone_hash(
        User.model_validate(
            {
                "_id": new_id(),
                "role": role,
                "name": name,
                "lang": lang,
                "phone_hash": hash_phone(phone, salt),
                "phone_last4": phone[-4:],
                "phone": phone,
            }
        )
    )


async def seed_mentor_network(db: Db, network: MentorNetwork, phone_salt: str) -> dict[str, int]:
    users = UserRepository(db)
    mentors = MentorRepository(db)
    chats = ConversationRepository(db)
    await mentors.upsert_organisations(
        [
            Organisation(id=o.id, name=o.name, kind=o.kind, district=o.district, state=o.state, about=o.about)
            for o in network.organisations
        ]
    )
    by_phone: dict[str, str] = {}
    cohort_of: dict[str, str] = {}
    for m in network.mentors:
        user = await _user(users, phone_salt, m.phone, "mentor", m.name, m.languages[0])
        by_phone[m.phone] = user.id
        point = GeoPoint.at(m.lat, m.lon) if m.lat is not None and m.lon is not None else None
        await mentors.upsert_mentors(
            [
                Mentor(
                    id=user.id,
                    organisation_id=m.organisation,
                    title=m.title,
                    career_ids=m.career_ids,
                    languages=m.languages,
                    help_offered=m.help,
                    district=m.district,
                    state=m.state,
                    point=point,
                )
            ]
        )
        if m.cohort is not None:
            cohort = await mentors.cohort_by_name(user.id, m.cohort.name)
            if cohort is None:
                cohort = await new_cohort(
                    mentors,
                    chats,
                    user.id,
                    CohortIn(
                        name=m.cohort.name,
                        about=m.cohort.about,
                        career_ids=m.career_ids,
                        district=m.district,
                        languages=m.languages,
                        open=m.cohort.open,
                    ),
                )
            cohort_of[m.phone] = cohort.id
    await mentors.upsert_openings(
        [
            Opening(
                id=o.id,
                organisation_id=o.organisation,
                title=o.title,
                kind=o.kind,
                about=o.about,
                district=o.district,
                state=o.state,
                career_ids=o.career_ids,
                skills=o.skills,
                link=o.link,
                open_until=o.open_until,
            )
            for o in network.openings
        ]
    )
    placed = 0
    for s in network.students:
        student = await _user(users, phone_salt, s.phone, "student", s.name, s.lang)
        cohort_id = cohort_of.get(s.cohort_of)
        cohort = await mentors.cohort(cohort_id) if cohort_id else None
        if cohort is not None:
            await mentors.set_member(cohort.id, student.id, "member")
            await chats.add_member(cohort.conversation_id, student.id)
            placed += 1
    return {
        "organisations": len(network.organisations),
        "mentors": len(network.mentors),
        "cohorts": len(cohort_of),
        "openings": len(network.openings),
        "students": placed,
    }
