"""One ready-made login per role, with a demo student who has everything filled in.

    uv run --env-file .env python -m scripts.seed_demo

Run after seed_careers, seed_missions and seed_mentors (it uses the career catalogue, the missions and
Meena Jadhav's study group). Safe to re-run: the demo student's data is rebuilt each time. Log in with
the phone below and the development code (DEV_OTP, 1234 by default).

    student  9000000001  Priya Jadhav: B.Com year 2 in Satara; Kaabil Card made, a plan with three
                         paths, in Meena's study group with chat, one mission approved by Meena (money
                         shown) and one in progress, bought Meena's module
    mentor   9800020004  Meena Jadhav: runs Priya's group, has endorsed her, signs her missions, sells
                         two modules (one free); four more students in her group (My students):
                         Rohit (a mission photo waiting for her), Sakshi (a skill she vouched for),
                         Amol (referred to a job), Neha (just joined, no card yet)
    partner  9000200001  Gram Panchayat Velhe
    admin    9000090001  Admin

There is no teacher login any more: the mentor view replaced the teacher view on 2026-11-28.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from kaabil.core.config import load_settings
from kaabil.integrations.agents.proof import read_photo
from kaabil.models import (
    CareerPlan,
    ChatMessage,
    CohortMember,
    Endorsement,
    LedgerEntry,
    MentorModule,
    MissionTask,
    ModulePurchase,
    Profile,
    Referral,
    User,
)
from kaabil.repositories.conversation_repository import ConversationRepository
from kaabil.repositories.mentor_repository import MentorRepository
from kaabil.repositories.mongo import connect, ensure_indexes, new_id, to_mongo
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.auth_service import hash_phone
from kaabil.shared.common import utcnow
from kaabil.shared.domain import (
    CareerCard,
    CareerRouteCard,
    Fact,
    KaabilCard,
    ProfileFields,
    Studies,
    WhyPoint,
)
from kaabil.shared.missions import ProofCheck, hash_bands
from kaabil.shared.modules import split
from scripts.seed_careers import read_catalogue
from scripts.seed_missions import read_missions

STUDENT = "+919000000001"
MENTOR = "+919800020004"  # Meena Jadhav, from mentors.example.json
PARTNER = "+919000200001"
ADMIN = "+919000090001"
GROUP = "Sarkari naukri study group"
PLACE = {"village": "Limb", "district": "Satara", "state": "Maharashtra"}

FACTS: dict[str, Any] = {
    "course_level": "ug",
    "course_name": "B.Com",
    "year_of_study": 2,
    "district": "Satara",
    "state": "Maharashtra",
    "age": 19,
    "can_relocate": "district",
    "study_mode": "regular",
    "institution_type": "aided",
    "last_exam_percent": 71,
}
FIELDS = ProfileFields(
    daily_life="Goes to college in Satara by bus, helps at her uncle's grocery shop in the evenings.",
    interests=["Accounts and numbers", "Banking", "Helping people with forms"],
    skills=["Keeps the shop's daily accounts", "Uses Excel", "Explains UPI to elders"],
    goals=["A steady job in a bank or office", "Help her family's income"],
    proud_moment="Found a Rs 2,000 mistake in the shop's monthly accounts and fixed it.",
)
PLAN = [
    (
        "accountant",
        "strong",
        "You already keep real accounts every day.",
        "maine dukaan ka hisaab sambhala",
        ["Learn Tally in the next holidays", "Ask the shop's CA about a summer internship"],
    ),
    (
        "bank_clerk",
        "good",
        "You want a steady job and you like banking.",
        None,
        ["Start IBPS Clerk practice papers", "Join Meena's study group sessions"],
    ),
    (
        "gst_practitioner",
        "possible",
        "You help people with forms and know the shop's bills.",
        None,
        ["Watch the free GST basics course", "Help the shop file its next GST return"],
    ),
]
MENTEES: list[dict[str, Any]] = [
    {
        "phone": "+919000000002",
        "name": "Rohit Kale",
        "lang": "mr",
        "birth_year": 2005,
        "facts": {
            "course_level": "ug",
            "course_name": "B.A.",
            "year_of_study": 3,
            "district": "Satara",
            "age": 21,
        },
        "fields": {
            "daily_life": "Studies B.A. in Wai and runs the village library's evening hour.",
            "interests": ["Reading", "Government jobs"],
            "skills": ["Keeps the library register", "Speaks to elders easily"],
            "goals": ["Clear the MPSC clerk exam"],
            "proud_moment": "Got 40 new members for the village library.",
        },
        "mission": "library_catalogue",  # photo sent, waiting for Meena
    },
    {
        "phone": "+919000000003",
        "name": "Sakshi Mane",
        "lang": "hi",
        "birth_year": 2008,
        "facts": {"class_level": 12, "school_stream": "commerce", "district": "Satara", "age": 17},
        "fields": {
            "daily_life": "Class 12 commerce in Koregaon; helps her mother's tailoring orders on weekends.",
            "interests": ["Banking", "Numbers"],
            "skills": ["Keeps the tailoring order book", "Quick mental maths"],
            "goals": ["Bank job after B.Com"],
            "proud_moment": "Topped accounts in Class 11.",
        },
        "vouch": ("Quick mental maths", "Solved every mock puzzle in our Sunday session."),
    },
    {
        "phone": "+919000000004",
        "name": "Amol Jagtap",
        "lang": "mr",
        "birth_year": 2006,
        "facts": {
            "course_level": "iti",
            "course_name": "ITI Electrician",
            "year_of_study": 1,
            "district": "Satara",
            "age": 20,
        },
        "fields": {
            "daily_life": "ITI electrician course in Karad; fixes wiring for neighbours.",
            "interests": ["Electrical work", "Solar"],
            "skills": ["House wiring", "Fixes fans and motors"],
            "goals": ["Apprenticeship, then his own shop"],
            "proud_moment": "Rewired his school's computer lab safely.",
        },
        "refer": "gvt_electrician_apprentice",
    },
    {
        "phone": "+919000000005",
        "name": "Neha Salunkhe",
        "lang": "hi",
        "birth_year": 2007,
        "facts": None,  # just joined: no Know me yet
    },
]

CHAT = [
    ("mentor", "Namaste everyone! This week: one IBPS Clerk mock test each. Share your score here."),
    ("student", "Didi, I got 62 in the mock. Reasoning was hard."),
    ("mentor", "Good start Priya! Do 20 puzzles a day for reasoning. We will practise together on Sunday."),
]


async def _user(users: UserRepository, salt: str, phone: str, role: str, name: str, **extra: Any) -> User:
    return await users.upsert_by_phone_hash(
        User.model_validate(
            {
                "_id": new_id(),
                "role": role,
                "name": name,
                "phone_hash": hash_phone(phone, salt),
                "phone_last4": phone[-4:],
                "phone": phone,
                **extra,
            }
        )
    )


def _plan_cards() -> list[CareerCard]:
    careers = {c.id: c for c in read_catalogue().careers}
    cards = []
    for career_id, fit, why, quote, steps in PLAN:
        c = careers[career_id]
        r = c.routes[0]
        cards.append(
            CareerCard(
                career_id=c.id,
                title=c.title.get("hi"),
                sector=c.sector,
                stem=c.stem,
                work_type=[str(w) for w in c.work_type][:3],
                summary=c.summary,
                fit=fit,  # type: ignore[arg-type]
                route=CareerRouteCard(
                    id=r.id,
                    label=r.label,
                    where=r.where,
                    duration=r.duration,
                    cost_min=r.cost.min,
                    cost_max=r.cost.max,
                    cost_note=r.cost.note,
                    steps=r.steps,
                    status="after_current",
                    status_reasons=["After your B.Com"],
                ),
                other_routes=[x.id for x in c.routes[1:]],
                why=[WhyPoint(point=why, quote=quote)],
                first_steps=steps,
                earn_after=c.earn_after,
                pay_start=c.pay.start,
                pay_basis=c.pay.basis,
            )
        )
    return cards


MODULES: list[dict[str, Any]] = [
    {
        "title": "Bank exam: first 30 days",
        "about": "A plan for your first month of IBPS and SBI clerk preparation, an hour a day.",
        "career_ids": ["bank_clerk"],
        "lang": "en",
        "price": 0,
        "lessons": [
            {"title": "What the exam asks", "body": "Prelims has English, numbers and reasoning, one hour."},
            {"title": "An hour a day", "body": "20 minutes numbers, 20 reasoning, 20 English. Every day."},
        ],
    },
    {
        "title": "Numbers fast: shortcuts for bank exams",
        "about": "Percentages, ratios and simple interest the quick way, with practice sets.",
        "career_ids": ["bank_clerk", "ssc_cgl"],
        "lang": "en",
        "price": 49,
        "lessons": [
            {"title": "Percentages in your head", "body": "10% is one place left; 5% is half of that."},
            {"title": "Ratios", "body": "Write both sides as parts of one whole, then share."},
            {"title": "Simple interest", "body": "Interest = amount x rate x years / 100."},
        ],
    },
]


def _proof_photo() -> tuple[bytes, str]:
    """A plain demo photo (a shelf of books), resized and hashed as the Proof Checker would."""
    import io
    import random

    from PIL import Image, ImageDraw

    rng = random.Random(7)
    img = Image.new("RGB", (900, 600), (236, 228, 210))
    draw = ImageDraw.Draw(img)
    for row in range(4):
        x = 30
        while x < 860:
            w = rng.randint(18, 40)
            draw.rectangle(
                (x, 40 + row * 140, x + w, 160 + row * 140),
                fill=tuple(rng.randint(40, 200) for _ in range(3)),
            )
            x += w + 4
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    photo = read_photo(buf.getvalue())
    return photo.jpeg, photo.dhash


async def _seed_mentees(
    db: Any,
    users: UserRepository,
    mentors: MentorRepository,
    chats: ConversationRepository,
    salt: str,
    mentor: User,
    cohort_id: str,
    conversation_id: str,
    now: Any,
) -> None:
    for i, m in enumerate(MENTEES):
        student = await _user(users, salt, m["phone"], "student", m["name"], lang=m["lang"])
        sid = student.id
        await db[User.collection].update_one(
            {"_id": sid},
            {
                "$set": {
                    "place": {"district": "Satara", "state": "Maharashtra"},
                    "birth_year": m["birth_year"],
                    "consent_at": now,
                }
            },
        )
        await mentors.set_member(cohort_id, sid, "member")
        await db[CohortMember.collection].update_one(
            {"cohort_id": cohort_id, "student_id": sid},
            {"$set": {"created_at": now - timedelta(days=20 - 4 * i)}},
        )
        await chats.add_member(conversation_id, sid)
        await db[Profile.collection].delete_many({"student_id": sid})
        await db[MissionTask.collection].delete_many({"student_id": sid})
        await db[Endorsement.collection].delete_many({"student_id": sid})
        await db[Referral.collection].delete_many({"student_id": sid})
        if m["facts"] is None:
            continue
        fields = ProfileFields.model_validate(m["fields"])
        facts = [Fact(key=k, value=v, confirmed=True) for k, v in m["facts"].items()]
        studies = Studies.from_facts(facts)
        profile = Profile.model_validate(
            {
                "_id": new_id(),
                "student_id": sid,
                "fields": fields,
                "facts": facts,
                "status": "saved",
                "card": KaabilCard(
                    first_name=m["name"].split()[0],
                    lang="en",
                    studies=studies.label(),
                    place=studies.place(),
                    strengths=fields.skills,
                    interests=fields.interests,
                    goals=fields.goals,
                    proud_moment=fields.proud_moment,
                    share_code=f"DEMO{i + 2:04d}",
                ),
            }
        )
        doc = to_mongo(profile)
        doc["card"] = profile.card.model_dump(mode="json") if profile.card else None
        doc["fields"] = profile.fields.model_dump(mode="json")
        doc["facts"] = [f.model_dump(mode="json") for f in profile.facts]
        await db[Profile.collection].insert_one(doc)
        if "mission" in m:
            jpeg, dhash = _proof_photo()
            check = ProofCheck(
                shows_task="met",
                what_it_shows="Shelves of books with numbered labels",
                gps="missing",
                time="met",
                taken_at=now - timedelta(hours=3),
            )
            task = MissionTask.model_validate(
                {
                    "_id": new_id(),
                    "student_id": sid,
                    "mission_id": m["mission"],
                    "mentor_id": mentor.id,
                    "status": "submitted",
                    "accepted_at": now - timedelta(days=1),
                    "submitted_at": now - timedelta(hours=2),
                    "photo_jpeg": jpeg,
                    "photo_hash": dhash,
                    "photo_hash_bands": hash_bands(dhash),
                    "check": check,
                    "attempts": 1,
                }
            )
            raw = to_mongo(task)
            raw["check"] = check.model_dump(mode="python")
            await db[MissionTask.collection].insert_one(raw)
        if "vouch" in m:
            skill, note = m["vouch"]
            await mentors.endorse(mentor.id, sid, skill, note)
        if "refer" in m:
            await mentors.insert_referral(
                Referral(
                    id=new_id(),
                    mentor_id=mentor.id,
                    student_id=sid,
                    opening_id=m["refer"],
                    note="Apply this week",
                )
            )


async def seed() -> None:
    settings = load_settings()
    client = connect(settings.mongo_url)
    try:
        db = client[settings.mongo_db]
        await ensure_indexes(db)
        salt = settings.phone_salt
        users = UserRepository(db)
        mentors = MentorRepository(db)
        chats = ConversationRepository(db)

        await _user(users, salt, PARTNER, "partner", "Gram Panchayat Velhe", partner_type="panchayat")
        await _user(users, salt, ADMIN, "admin", "Admin", lang="en")
        mentor = await users.by_phone_hash(hash_phone(MENTOR, salt))
        if mentor is None:
            raise SystemExit("Run scripts.seed_mentors first (Meena Jadhav is the demo mentor)")
        student = await _user(users, salt, STUDENT, "student", "Priya Jadhav", lang="hi")
        sid, now = student.id, utcnow()

        await db[User.collection].update_one(
            {"_id": sid},
            {
                "$set": {"place": PLACE, "birth_year": 2007, "consent_at": now},
                "$unset": {"class_id": ""},
            },
        )

        # Know me: confirmed facts and the Kaabil Card (no one checks it)
        profiles = db[Profile.collection]
        raw = await profiles.find_one({"student_id": sid})
        profile = Profile.model_validate(
            {
                "_id": raw["_id"] if raw else new_id(),
                "student_id": sid,
                "fields": FIELDS,
                "facts": [Fact(key=k, value=v, confirmed=True) for k, v in FACTS.items()],  # type: ignore[arg-type]
                "status": "saved",
                "card": KaabilCard(
                    first_name="Priya",
                    lang="en",
                    studies="B.Com, year 2",
                    place="Satara, Maharashtra",
                    strengths=FIELDS.skills,
                    interests=FIELDS.interests,
                    goals=FIELDS.goals,
                    proud_moment=FIELDS.proud_moment,
                    share_code="PRIYA026",
                ),
            }
        )
        doc = to_mongo(profile)
        doc["card"] = profile.card.model_dump(mode="json") if profile.card else None  # as ProfileRepository
        doc["fields"] = profile.fields.model_dump(mode="json")
        doc["facts"] = [f.model_dump(mode="json") for f in profile.facts]
        await profiles.replace_one({"_id": profile.id}, doc, upsert=True)

        # Plan my path
        plans = db[CareerPlan.collection]
        raw = await plans.find_one({"student_id": sid})
        plan = CareerPlan.model_validate(
            {
                "_id": raw["_id"] if raw else new_id(),
                "student_id": sid,
                "thread_id": raw["thread_id"] if raw else new_id(),
                "message_id": "demo-plan-0001",
                "lang": "hi",
                "cards": _plan_cards(),
                "summary": "Priya is good with accounts and wants a steady job; banking paths fit.",
                "profile_read": "Keeps her family shop's accounts; wants a bank or office job.",
                "catalogue_version": read_catalogue().version,
            }
        )
        await plans.replace_one({"_id": plan.id}, to_mongo(plan), upsert=True)

        # Mentors: Meena's group, with a short chat and an endorsement
        cohort = await mentors.cohort_by_name(mentor.id, GROUP)
        if cohort is None:
            raise SystemExit(f"Meena's group '{GROUP}' is missing: run scripts.seed_mentors first")
        await mentors.set_member(cohort.id, sid, "member")
        await db[CohortMember.collection].update_one(
            {"cohort_id": cohort.id, "student_id": sid}, {"$set": {"created_at": now - timedelta(days=30)}}
        )
        await chats.add_member(cohort.conversation_id, sid)
        await db[ChatMessage.collection].delete_many(
            {"conversation_id": cohort.conversation_id, "sender_id": {"$in": [sid, mentor.id]}}
        )
        start = now - timedelta(hours=len(CHAT))
        for i, (who, text) in enumerate(CHAT):
            sender = mentor if who == "mentor" else student
            await chats.add_message(
                ChatMessage.model_validate(
                    {
                        "_id": new_id(),
                        "conversation_id": cohort.conversation_id,
                        "sender_id": sender.id,
                        "sender_role": sender.role,
                        "lang": "en",
                        "text": text,
                        "texts": {"en": text},
                        "created_at": start + timedelta(hours=i),
                    }
                )
            )
        endorsement = Endorsement(
            id=new_id(),
            mentor_id=mentor.id,
            student_id=sid,
            skill="Accounts",
            note="Keeps clean daily accounts for a real shop.",
        )
        await db[Endorsement.collection].delete_many({"student_id": sid, "mentor_id": mentor.id})
        await db[Endorsement.collection].insert_one(to_mongo(endorsement))

        # Gaon Missions: one approved by Meena (money in the ledger), one in progress
        missions = {m.id: m for m in read_missions().missions}
        await db[MissionTask.collection].delete_many({"student_id": sid})
        await db[LedgerEntry.collection].delete_many({"student_id": sid})
        done = MissionTask.model_validate(
            {
                "_id": new_id(),
                "student_id": sid,
                "mission_id": "crop_price_board",
                "mentor_id": mentor.id,
                "status": "approved",
                "accepted_at": now - timedelta(days=3),
                "submitted_at": now - timedelta(days=2),
                "attempts": 1,
                "mentor_note": "Clear photo, well done.",
                "decided_by": mentor.id,
                "decided_at": now - timedelta(days=1),
            }
        )
        doing = MissionTask.model_validate(
            {
                "_id": new_id(),
                "student_id": sid,
                "mission_id": "library_catalogue",
                "mentor_id": mentor.id,
            }
        )
        await db[MissionTask.collection].insert_many([to_mongo(done), to_mongo(doing)])
        pay = missions["crop_price_board"].pay
        funder = missions["crop_price_board"].funded_by
        await db[LedgerEntry.collection].insert_many(
            [
                to_mongo(
                    LedgerEntry.model_validate(
                        {
                            "_id": new_id(),
                            "task_id": done.id,
                            "mission_id": done.mission_id,
                            "student_id": sid,
                            "payee": payee,
                            "payee_id": payee_id,
                            "rupees": rupees,
                            "status": status,
                            "funded_by": funder,
                        }
                    )
                )
                for payee, payee_id, rupees, status in [
                    ("student", sid, pay.student, "owed"),
                    ("mentor", mentor.id, pay.mentor, "owed"),
                    ("kaabil", None, pay.kaabil, "fee"),
                ]
            ]
        )

        # Meena's modules: one free, one paid that Priya bought (simulated payment)
        await db[ModulePurchase.collection].delete_many({"mentor_id": mentor.id})
        await db[MentorModule.collection].delete_many({"mentor_id": mentor.id})
        free, paid = (
            MentorModule.model_validate({"_id": new_id(), "mentor_id": mentor.id, **m}) for m in MODULES
        )
        await db[MentorModule.collection].insert_many([to_mongo(free), to_mongo(paid)])
        mentor_rupees, kaabil_rupees = split(paid.price)
        await db[ModulePurchase.collection].insert_one(
            to_mongo(
                ModulePurchase.model_validate(
                    {
                        "_id": new_id(),
                        "module_id": paid.id,
                        "student_id": sid,
                        "mentor_id": mentor.id,
                        "price": paid.price,
                        "mentor_rupees": mentor_rupees,
                        "kaabil_rupees": kaabil_rupees,
                    }
                )
            )
        )

        # More students in Meena's group, so her "My students" list shows each kind
        await _seed_mentees(db, users, mentors, chats, salt, mentor, cohort.id, cohort.conversation_id, now)
    finally:
        await client.close()
    print(__doc__.split("\n\n", 2)[2].rstrip())


if __name__ == "__main__":
    asyncio.run(seed())
