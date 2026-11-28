"""The daily alert jobs on MongoDB with a fake clock: deadline alerts at 7, 3, 1 and 0 days, each once."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from kaabil.integrations.embeddings import FakeEmbedder
from kaabil.models import EligibilityCheck, Job
from kaabil.repositories.mongo import Db, connect, ensure_indexes, new_id
from kaabil.repositories.scheme_repository import SchemeRepository
from kaabil.services.alert_jobs import deadline_bucket, make_deadline_alerts, next_daily_run
from kaabil.services.catalogue_service import seed_schemes
from kaabil.services.job_service import make_job_runner
from kaabil.services.notification_service import make_notification_service
from kaabil.shared.domain import Deadline, SchemeResult
from scripts.seed_schemes import read_schemes
from tests.conftest import MONGO_URL


def run_db(name: str, work: Callable[[Db], Awaitable[None]]) -> None:
    async def run() -> None:
        client = connect(MONGO_URL)
        try:
            db = client[name]
            await ensure_indexes(db)
            await work(db)
        finally:
            await client.close()

    asyncio.run(run())


def india_midnight(day: int, month: int = 11) -> datetime:
    """00:10 India time on that day of 2026, as UTC."""
    return datetime(2026, month, day, 0, 10, tzinfo=UTC) - timedelta(hours=5, minutes=30)


def result(scheme_id: str, status: str) -> SchemeResult:
    return SchemeResult.model_validate(
        {
            "scheme_id": scheme_id,
            "scheme_name": scheme_id,
            "status": status,
            "criteria": [],
            "amounts": [],
            "deadline": Deadline().model_dump(),
            "deadline_passed": False,
            "apply_url": "https://scholarships.gov.in/",
            "rule_version": 1,
        }
    )


async def save_check(db: Db, student_id: str, results: list[SchemeResult]) -> None:
    await SchemeRepository(db).save_check(
        EligibilityCheck(
            id=new_id(),
            student_id=student_id,
            thread_id=new_id(),
            message_id=f"m-{student_id}",
            lang="en",
            results=results,
            summary="test",
            catalogue_version=1,
        )
    )


def test_buckets_and_daily_time() -> None:
    assert [deadline_bucket(d) for d in (-1, 0, 1, 2, 3, 4, 7, 8)] == [None, 0, 1, 3, 3, 7, 7, None]
    late_evening = datetime(2026, 11, 27, 18, 0, tzinfo=UTC)  # 23:30 India time
    assert next_daily_run(late_evening) == datetime(2026, 11, 27, 18, 35, tzinfo=UTC)
    after_run = datetime(2026, 11, 27, 18, 40, tzinfo=UTC)  # 00:10 India time on the 28th
    assert next_daily_run(after_run) == datetime(2026, 11, 28, 18, 35, tzinfo=UTC)


def test_deadline_alerts_at_7_3_1_and_0_days_each_once(mongo_db_name: str) -> None:
    # PM-USP and both AICTE Pragati schemes close on 30/11/2026 in the catalogue.
    likely, refused, unsure = new_id(), new_id(), new_id()

    async def work(db: Db) -> None:
        await seed_schemes(SchemeRepository(db), read_schemes(), FakeEmbedder())
        await save_check(
            db, likely, [result("pm_usp_csss", "eligible"), result("mh_rajarshi_shahu_fee", "eligible")]
        )
        await save_check(db, refused, [result("pm_usp_csss", "not_eligible")])
        await save_check(db, unsure, [result("aicte_pragati_degree", "not_sure")])
        notes = make_notification_service(db)
        schemes = SchemeRepository(db)

        assert await make_deadline_alerts(schemes, notes, india_midnight(20)) == 0, "10 days left: none"
        for day in range(23, 31):  # 7 days left down to the last day, the job run twice a day
            await make_deadline_alerts(schemes, notes, india_midnight(day))
            await make_deadline_alerts(schemes, notes, india_midnight(day) + timedelta(hours=12))
        await make_deadline_alerts(schemes, notes, india_midnight(1, 12))  # closed: nothing

        mine = [n async for n in db["notifications"].find({"user_id": likely}).sort("_id", 1)]
        assert [(n["text_key"], n["values"]["days"]) for n in mine] == [
            ("deadline.days_left", 7),
            ("deadline.days_left", 3),
            ("deadline.tomorrow", 1),
            ("deadline.today", 0),
        ]
        assert mine[0]["values"] == {
            "scheme": mine[0]["values"]["scheme"],
            "scheme_id": "pm_usp_csss",
            "days": 7,
            "closes_on": "30/11/2026",
        }
        assert mine[0]["key"] == f"deadline:pm_usp_csss:{likely}:2026-11-30:7d"
        assert await db["notifications"].count_documents({"user_id": refused}) == 0, "not eligible: no alert"
        assert await db["notifications"].count_documents({"user_id": unsure}) == 4, "not sure still gets them"

    run_db(mongo_db_name, work)


def test_a_missed_day_is_caught_up_with_the_real_days_left(mongo_db_name: str) -> None:
    student = new_id()

    async def work(db: Db) -> None:
        await seed_schemes(SchemeRepository(db), read_schemes(), FakeEmbedder())
        await save_check(db, student, [result("pm_usp_csss", "eligible")])
        notes = make_notification_service(db)
        await make_deadline_alerts(SchemeRepository(db), notes, india_midnight(25))  # 5 days left
        await make_deadline_alerts(SchemeRepository(db), notes, india_midnight(26))  # 4: same 7 day alert
        found = [n async for n in db["notifications"].find({"user_id": student})]
        assert [(n["key"].rsplit(":", 1)[1], n["values"]["days"]) for n in found] == [("7d", 5)]

    run_db(mongo_db_name, work)


def test_the_worker_runs_the_daily_job_just_after_midnight_india_time(mongo_db_name: str) -> None:
    student = new_id()
    clock = [datetime(2026, 11, 27, 6, 0, tzinfo=UTC)]  # 11:30 India time, 3 days to go

    async def work(db: Db) -> None:
        await seed_schemes(SchemeRepository(db), read_schemes(), FakeEmbedder())
        await save_check(db, student, [result("pm_usp_csss", "eligible")])
        runner = make_job_runner(db, make_notification_service(db), clock=lambda: clock[0])
        await runner.schedule_recurring()
        job: dict[str, Any] | None = await db["jobs"].find_one({"_id": "deadline_alerts"})
        assert job is not None
        assert Job.model_validate(job).run_at.replace(tzinfo=UTC) == datetime(
            2026, 11, 27, 18, 35, tzinfo=UTC
        )
        await runner.run_due()
        assert await db["notifications"].count_documents({"user_id": student}) == 0, "not due yet"
        clock[0] = datetime(2026, 11, 27, 18, 36, tzinfo=UTC)  # 00:06 on the 28th: 2 days left
        await runner.run_due()
        note = await db["notifications"].find_one({"user_id": student})
        assert note is not None and note["values"]["days"] == 2

    run_db(mongo_db_name, work)
