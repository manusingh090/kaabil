"""A second demo student with everything filled in, for recording the full walk-through.

    uv run --env-file .env python -m scripts.seed_showcase

Run after seed_demo (it uses Meena's group and modules and the demo vacancies). Safe to re-run: the
student's data is rebuilt each time. Her scholarship results are judged for real (the rules engine plus
the AI reading the official clauses), so OpenRouter must be set up for the full result; without it the
rules alone decide and the rest shows "not sure". Log in with the development code (1234).

    student  9000000010  Sneha Patil: B.Sc year 1 at a government college in Satara (Koregaon).
                         Kaabil Card with two Proofs of Skill (a Gaon Mission signed by Meena and a
                         farm survey job confirmed by Jadhav Agro), a mentor's vouch, five career
                         paths that all have cost, salary and payback charts, scholarships she is
                         eligible for, Meena's group and chat, a bought module, a referral, alerts,
                         one job she is accepted for (send the photo live) and one she asked about.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from kaabil.core.config import load_settings
from kaabil.integrations.agents.eligibility_runtime import EligibilityAgent
from kaabil.models import (
    CareerPlan,
    ChatMessage,
    CohortMember,
    EligibilityCheck,
    EmployerJob,
    Endorsement,
    JobHire,
    LedgerEntry,
    MentorModule,
    MissionTask,
    ModulePurchase,
    Notification,
    Profile,
    Referral,
    User,
)
from kaabil.repositories.conversation_repository import ConversationRepository
from kaabil.repositories.mentor_repository import MentorRepository
from kaabil.repositories.mongo import connect, ensure_indexes, new_id, to_mongo
from kaabil.repositories.scheme_repository import SchemeRepository
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.auth_service import hash_phone
from kaabil.services.chat_service import chat_runtime
from kaabil.services.embedding_service import embedding_runtime
from kaabil.services.notification_service import make_notification_service
from kaabil.shared.common import utcnow
from kaabil.shared.domain import (
    CareerCard,
    CareerRouteCard,
    Fact,
    FactValue,
    KaabilCard,
    ProfileFields,
    WhyPoint,
)
from kaabil.shared.missions import ProofCheck, hash_bands
from kaabil.shared.modules import split
from scripts.seed_careers import read_catalogue
from scripts.seed_demo import GROUP, MENTOR, _proof_photo, _user
from scripts.seed_missions import read_missions

PHONE = "+919000000010"
NAME = "Sneha Patil"
PLACE = {"village": "Koregaon", "district": "Satara", "state": "Maharashtra"}

FACTS: dict[str, FactValue] = {
    "course_level": "ug",
    "course_name": "B.Sc",
    "year_of_study": 1,
    "district": "Satara",
    "state": "Maharashtra",
    "age": 18,
    "can_relocate": "state",
    "study_mode": "regular",
    "institution_type": "government",
    "class12_percentile": 88,
    "last_exam_percent": 84,
    "family_income_inr_year": 240000,
    "holds_other_scholarship": False,
    "gender": "female",
    "social_category": "general",
    "disability": False,
}
FIELDS = ProfileFields(
    daily_life=(
        "Takes the 7 am bus to her B.Sc college in Satara, helps on the family's soybean farm on weekends "
        "and teaches maths to five neighbourhood children in the evening."
    ),
    interests=["Maths and data", "Government service", "Teaching children", "Farming"],
    skills=[
        "Teaches maths to younger children",
        "Keeps the farm's crop and spending records",
        "Uses Excel and Google Sheets",
        "Speaks up at the gram sabha",
    ],
    goals=["Become a government officer in Maharashtra", "Help farmers in her village get their due"],
    proud_moment="Helped 12 farmers in her village apply for crop insurance on time.",
)
PLAN: list[tuple[str, str, str, str | None, list[str]]] = [
    (
        "talathi",
        "strong",
        "You already keep the farm's land and crop records and help farmers with forms.",
        "maine 12 kisaanon ka fasal bima bharwaaya",
        ["Learn to read a 7/12 extract with your father", "Practise Marathi typing 15 minutes a day"],
    ),
    (
        "mpsc_state_services",
        "good",
        "You want to serve in Maharashtra and you speak up for your village.",
        "gram sabha mein bolti hoon",
        ["Read the MPSC Rajyaseva syllabus this month", "Join Meena's study group sessions"],
    ),
    (
        "police_sub_inspector",
        "good",
        "You want a government post close to people, and you are fit and confident.",
        None,
        ["Start a 2 km morning run", "Solve one MPSC Combined paper a week"],
    ),
    (
        "bank_po",
        "possible",
        "You are good with numbers and records.",
        None,
        ["Try one free IBPS PO mock test", "Learn simple interest and percentages fast"],
    ),
    (
        "secondary_teacher",
        "possible",
        "You already teach maths to children every evening.",
        "shaam ko bachchon ko ganit padhaati hoon",
        ["Keep teaching your evening class", "Ask your college about the B.Ed entrance"],
    ),
]
CHAT = [
    ("student", "Meena tai, I want to try for Talathi. Should I start now in first year?"),
    ("mentor", "Yes Sneha. Start with Marathi typing and the 7/12 extract. 30 minutes a day is enough."),
    ("student", "I helped 12 farmers file crop insurance this week!"),
    ("mentor", "That is exactly the work a Talathi does. I have vouched for it on your card."),
]


def plan_cards() -> list[CareerCard]:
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
                    status_reasons=["After your B.Sc"],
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
        notes = make_notification_service(db)
        mentor = await users.by_phone_hash(hash_phone(MENTOR, salt))
        cohort = await mentors.cohort_by_name(mentor.id, GROUP) if mentor else None
        if mentor is None or cohort is None:
            raise SystemExit("Run scripts.seed_mentors and scripts.seed_demo first")
        student = await _user(users, salt, PHONE, "student", NAME, lang="hi")
        sid, now = student.id, utcnow()
        await db[User.collection].update_one(
            {"_id": sid},
            {"$set": {"place": PLACE, "birth_year": 2008, "consent_at": now, "sensitive_consent_at": now}},
        )

        # Start clean, so a re-run rebuilds everything
        for model in (MissionTask, LedgerEntry, JobHire, ModulePurchase, Notification, Referral, Endorsement):
            await db[model.collection].delete_many({"student_id": sid})
        await db[Notification.collection].delete_many({"user_id": sid})
        await db[EmployerJob.collection].update_many({}, {"$pull": {"interested": sid}})

        # Know me: confirmed facts and the Kaabil Card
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
                    first_name="Sneha",
                    lang="en",
                    studies="B.Sc, year 1",
                    place="Koregaon, Satara",
                    strengths=FIELDS.skills,
                    interests=FIELDS.interests,
                    goals=FIELDS.goals,
                    proud_moment=FIELDS.proud_moment,
                    share_code="SNEHA010",
                ),
            }
        )
        doc = to_mongo(profile)
        doc["card"] = profile.card.model_dump(mode="json") if profile.card else None
        doc["fields"] = profile.fields.model_dump(mode="json")
        doc["facts"] = [f.model_dump(mode="json") for f in profile.facts]
        await profiles.replace_one({"_id": profile.id}, doc, upsert=True)

        # Plan my path: five paths, each with cost, salary and payback data
        plans = db[CareerPlan.collection]
        raw = await plans.find_one({"student_id": sid})
        plan = CareerPlan.model_validate(
            {
                "_id": raw["_id"] if raw else new_id(),
                "student_id": sid,
                "thread_id": raw["thread_id"] if raw else new_id(),
                "message_id": "showcase-plan-0001",
                "lang": "hi",
                "cards": plan_cards(),
                "summary": "Sneha keeps records, helps farmers and wants to serve; state jobs fit best.",
                "profile_read": "B.Sc student who keeps farm records, teaches children and helps farmers.",
                "catalogue_version": read_catalogue().version,
            }
        )
        await plans.replace_one({"_id": plan.id}, to_mongo(plan), upsert=True)

        # Find money: judged for real, as the chat does
        schemes = await SchemeRepository(db).catalogue()
        async with (
            embedding_runtime(settings.embeddings) as embedder,
            chat_runtime(db, settings, embedder) as chat,
        ):
            if chat is None:
                raise SystemExit("OpenRouter is not set up: Find money needs it to read the clauses")
            results, used, summary = await EligibilityAgent(chat.api, schemes).judge_all(FACTS)
        await SchemeRepository(db).save_check(
            EligibilityCheck.model_validate(
                {
                    "_id": new_id(),
                    "student_id": sid,
                    "thread_id": new_id(),
                    "message_id": "showcase-money-0001",
                    "lang": "hi",
                    "results": results,
                    "summary": summary,
                    "facts_used": used,
                    "catalogue_version": 1,
                }
            )
        )
        statuses = {r.scheme_id: r.status for r in results}

        # Mentors: Meena's group, a short chat, a vouch and a referral
        await mentors.set_member(cohort.id, sid, "member")
        await db[CohortMember.collection].update_one(
            {"cohort_id": cohort.id, "student_id": sid}, {"$set": {"created_at": now - timedelta(days=20)}}
        )
        await chats.add_member(cohort.conversation_id, sid)
        await db[ChatMessage.collection].delete_many(
            {"conversation_id": cohort.conversation_id, "text": {"$in": [t for _, t in CHAT]}}
        )
        start = now - timedelta(minutes=30 * len(CHAT))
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
                        "created_at": start + timedelta(minutes=30 * i),
                    }
                )
            )
        await db[Endorsement.collection].insert_one(
            to_mongo(
                Endorsement(
                    id=new_id(),
                    mentor_id=mentor.id,
                    student_id=sid,
                    skill="Helping farmers with forms",
                    note="Helped 12 farmers file crop insurance on time.",
                )
            )
        )
        await mentors.insert_referral(
            Referral(
                id=new_id(),
                mentor_id=mentor.id,
                student_id=sid,
                opening_id="gvt_village_survey",
                note="Good first paid task for you",
            )
        )

        # Gaon Missions: one signed by Meena (money recorded), so the card shows a Proof of Skill
        mission = next(m for m in read_missions().missions if m.id == "sapling_with_guard")
        done = MissionTask.model_validate(
            {
                "_id": new_id(),
                "student_id": sid,
                "mission_id": mission.id,
                "mentor_id": mentor.id,
                "status": "approved",
                "accepted_at": now - timedelta(days=9),
                "submitted_at": now - timedelta(days=8),
                "attempts": 1,
                "mentor_note": "Saplings well guarded, good photo.",
                "decided_by": mentor.id,
                "decided_at": now - timedelta(days=7),
            }
        )
        await db[MissionTask.collection].insert_one(to_mongo(done))
        await db[LedgerEntry.collection].insert_many(
            [
                to_mongo(
                    LedgerEntry.model_validate(
                        {
                            "_id": new_id(),
                            "task_id": done.id,
                            "mission_id": mission.id,
                            "student_id": sid,
                            "payee": payee,
                            "payee_id": payee_id,
                            "rupees": rupees,
                            "status": status,
                            "funded_by": mission.funded_by,
                        }
                    )
                )
                for payee, payee_id, rupees, status in [
                    ("student", sid, mission.pay.student, "owed"),
                    ("mentor", mentor.id, mission.pay.mentor, "owed"),
                    ("kaabil", None, mission.pay.kaabil, "fee"),
                ]
            ]
        )

        # Gaon ke kaam: a farm survey confirmed by Jadhav Agro (a second Proof of Skill), the cycle
        # delivery job she is accepted for (send the photo live in the video), and a dairy job she asked about
        jobs = {
            j["message_sid"]: EmployerJob.model_validate(j)
            async for j in db[EmployerJob.collection].find({"message_sid": {"$regex": "^demo:"}})
        }
        jpeg, dhash = _proof_photo()
        hires: list[tuple[str, str, dict[str, Any]]] = [
            (
                "demo:jadhav_survey",
                "confirmed",
                {
                    "accepted_at": now - timedelta(days=6),
                    "submitted_at": now - timedelta(days=4),
                    "decided_at": now - timedelta(days=3),
                    "photo_jpeg": jpeg,
                    "photo_hash": dhash,
                    "photo_hash_bands": hash_bands(dhash),
                    "check": ProofCheck(shows_task="met", ai_checked=True, looks_ai_made="no", time="met"),
                    "attempts": 1,
                },
            ),
            ("demo:gupta_delivery", "accepted", {"accepted_at": now - timedelta(hours=5)}),
            ("demo:patil_milk", "interested", {}),
        ]
        for key, status, extra in hires:
            job = jobs.get(key)
            if job is None:
                raise SystemExit(f"Vacancy {key} is missing: run scripts.seed_demo first")
            hire = JobHire.model_validate(
                {
                    "_id": new_id(),
                    "job_id": job.id,
                    "student_id": sid,
                    "employer_id": job.owner_id,
                    "status": status,
                }
                | extra
            )
            raw_hire = to_mongo(hire)
            if hire.check is not None:
                raw_hire["check"] = hire.check.model_dump(mode="python")
            await db[JobHire.collection].insert_one(raw_hire)
            await db[EmployerJob.collection].update_one({"_id": job.id}, {"$addToSet": {"interested": sid}})
            if status != "interested":
                employer = await users.get(job.owner_id)
                values: dict[str, str | int] = {
                    "employer": employer.name if employer and employer.name else job.details.shop or "",
                    "role": job.details.role or "",
                    "phone": employer.phone if employer and employer.phone else "",
                    "job_id": job.id,
                }
                text_key = "job.confirmed" if status == "confirmed" else "job.accepted"
                await notes.notify(
                    key=f"showcase:{text_key}:{job.id}:{sid}",
                    kind="job",
                    channel="in_app",
                    text_key=text_key,
                    values=values,
                    user_id=sid,
                )

        # A scholarship deadline alert, as the daily worker would send
        for result in results:
            if result.status == "eligible" and result.deadline.closes_on:
                closes = result.deadline.closes_on
                await notes.notify(
                    key=f"showcase:deadline:{result.scheme_id}:{sid}",
                    kind="deadline",
                    channel="in_app",
                    text_key="deadline.days_left",
                    values={
                        "scheme": result.scheme_name,
                        "scheme_id": result.scheme_id,
                        "days": str(max((closes - now.date()).days, 1)),
                        "closes_on": closes.strftime("%d-%m-%Y"),
                    },
                    user_id=sid,
                )
                break

        # Meena's paid module, bought (simulated payment)
        paid = await db[MentorModule.collection].find_one({"mentor_id": mentor.id, "price": {"$gt": 0}})
        if paid is not None:
            mentor_rupees, kaabil_rupees = split(paid["price"])
            await db[ModulePurchase.collection].insert_one(
                to_mongo(
                    ModulePurchase.model_validate(
                        {
                            "_id": new_id(),
                            "module_id": paid["_id"],
                            "student_id": sid,
                            "mentor_id": mentor.id,
                            "price": paid["price"],
                            "mentor_rupees": mentor_rupees,
                            "kaabil_rupees": kaabil_rupees,
                        }
                    )
                )
            )
    finally:
        await client.close()
    print(__doc__.split("\n\n", 2)[2].rstrip())
    print("    scholarships:", ", ".join(f"{k} {v}" for k, v in statuses.items()))


if __name__ == "__main__":
    asyncio.run(seed())
