"""The worker's job runner on MongoDB with a fake clock: runs once, leases, retries with backoff, repeats."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from kaabil.models import Job
from kaabil.repositories.job_repository import JobRepository
from kaabil.repositories.mongo import Db, connect, ensure_indexes
from kaabil.services.job_service import (
    HEARTBEAT_EVERY_S,
    RECURRING,
    Handler,
    JobContext,
    JobRunner,
    backoff,
    make_job_runner,
    next_turn,
)
from kaabil.services.notification_service import make_notification_service
from kaabil.worker import work
from tests.conftest import MONGO_URL

START = datetime(2026, 11, 27, 9, 0, tzinfo=UTC)


class FakeClock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


def run_db(name: str, work_fn: Callable[[Db], Awaitable[None]]) -> None:
    async def run() -> None:
        client = connect(MONGO_URL)
        try:
            db = client[name]
            await ensure_indexes(db)
            await work_fn(db)
        finally:
            await client.close()

    asyncio.run(run())


def runner(db: Db, clock: FakeClock, handlers: dict[str, Handler], **kwargs: float) -> JobRunner:
    if not kwargs:
        return make_job_runner(db, make_notification_service(db), clock=clock, handlers=handlers)
    return JobRunner(
        JobRepository(db),
        handlers,
        lambda now: JobContext(db=db, notifications=make_notification_service(db), now=now),
        clock=clock,
        **kwargs,
    )


def recorder(calls: list[str]) -> Handler:
    async def handler(job: Job, ctx: JobContext) -> None:
        calls.append(job.id)

    return handler


def failing(calls: list[str]) -> Handler:
    async def handler(job: Job, ctx: JobContext) -> None:
        calls.append(job.id)
        raise RuntimeError("source page did not load")

    return handler


async def stored(db: Db, job_id: str) -> Job:
    job = await JobRepository(db).get(job_id)
    assert job is not None
    return job


def test_a_due_job_runs_once_and_a_future_one_waits(mongo_db_name: str) -> None:
    clock = FakeClock()
    calls: list[str] = []

    async def go(db: Db) -> None:
        jobs = runner(db, clock, {"ping": recorder(calls)})
        await jobs.schedule("ping", job_id="now")
        await jobs.schedule("ping", job_id="later", run_at=START + timedelta(hours=1))
        assert await jobs.run_due() == 1
        assert await jobs.run_due() == 0
        assert calls == ["now"]
        done = await stored(db, "now")
        assert done.status == "done" and done.done_at == START and done.lease_token is None
        clock.advance(3600)
        assert await jobs.run_due() == 1
        assert calls == ["now", "later"]

    run_db(mongo_db_name, go)


def test_two_workers_never_run_the_same_job(mongo_db_name: str) -> None:
    clock = FakeClock()
    calls: list[str] = []

    async def go(db: Db) -> None:
        first, second = (
            runner(db, clock, {"ping": recorder(calls)}),
            runner(db, clock, {"ping": recorder(calls)}),
        )
        for i in range(3):
            await first.schedule("ping", job_id=f"job{i}")
        ran = await asyncio.gather(*(w.run_one() for w in (first, second, first, second, first, second)))
        assert sum(ran) == 3
        assert sorted(calls) == ["job0", "job1", "job2"]

    run_db(mongo_db_name, go)


def test_a_held_lease_blocks_others_until_it_runs_out(mongo_db_name: str) -> None:
    clock = FakeClock()
    calls: list[str] = []

    async def go(db: Db) -> None:
        gate = asyncio.Event()
        started = asyncio.Event()

        async def slow(job: Job, ctx: JobContext) -> None:
            calls.append("slow")
            started.set()
            await gate.wait()

        first = runner(db, clock, {"ping": slow}, lease_s=60.0, timeout_s=30.0)
        second = runner(db, clock, {"ping": recorder(calls)}, lease_s=60.0, timeout_s=30.0)
        await first.schedule("ping", job_id="one")
        running = asyncio.create_task(first.run_one())
        await started.wait()
        assert await second.run_one() is False, "the lease is still held"
        clock.advance(61)  # the first worker is presumed dead
        assert await second.run_one() is True
        assert (await stored(db, "one")).status == "done"
        gate.set()
        assert await running is True  # it finished, but its late result is not saved over the new one
        job = await stored(db, "one")
        assert job.status == "done" and job.attempts == 0
        assert calls == ["slow", "one"]

    run_db(mongo_db_name, go)


def test_a_failure_is_retried_with_growing_waits_then_given_up(mongo_db_name: str) -> None:
    clock = FakeClock()
    calls: list[str] = []

    async def go(db: Db) -> None:
        jobs = runner(db, clock, {"fetch": failing(calls)})
        await jobs.schedule("fetch", job_id="f", max_attempts=3)
        assert await jobs.run_one()
        job = await stored(db, "f")
        assert job.status == "pending" and job.attempts == 1
        assert job.run_at == START + timedelta(seconds=30)
        assert job.last_error == "RuntimeError: source page did not load"
        assert not await jobs.run_one(), "not before the wait is over"
        clock.advance(30)
        assert await jobs.run_one()
        assert (await stored(db, "f")).run_at == clock.now + timedelta(seconds=60)
        clock.advance(60)
        assert await jobs.run_one()
        job = await stored(db, "f")
        assert job.status == "failed" and job.attempts == 3 and job.lease_token is None
        clock.advance(10_000)
        assert not await jobs.run_one()
        assert len(calls) == 3

    run_db(mongo_db_name, go)


def test_an_unknown_kind_or_a_timeout_counts_as_a_failure(mongo_db_name: str) -> None:
    clock = FakeClock()

    async def go(db: Db) -> None:
        async def hang(job: Job, ctx: JobContext) -> None:
            await asyncio.sleep(10)

        jobs = runner(db, clock, {"hang": hang}, lease_s=1.0, timeout_s=0.05)
        await jobs.schedule("nobody_handles_this", job_id="unknown", max_attempts=1)
        await jobs.schedule("hang", job_id="hang")
        await jobs.run_due()
        unknown = await stored(db, "unknown")
        assert unknown.status == "failed" and "no handler" in (unknown.last_error or "")
        assert (await stored(db, "hang")).last_error == "timed out after 0.05 s"

    run_db(mongo_db_name, go)


def test_a_recurring_job_is_scheduled_once_and_comes_back_on_its_rhythm(mongo_db_name: str) -> None:
    clock = FakeClock()
    calls: list[str] = []

    async def go(db: Db) -> None:
        jobs = runner(db, clock, {"heartbeat": recorder(calls), "tick": failing(calls)})
        await jobs.schedule_recurring()
        await jobs.schedule_recurring()
        assert await db["jobs"].count_documents({}) == len(RECURRING)
        again = await jobs.schedule("heartbeat", job_id="heartbeat", every_s=1, payload={"changed": True})
        assert again.every_s == HEARTBEAT_EVERY_S and again.payload == {}, "scheduling again changes nothing"

        assert await jobs.run_due() == 1
        beat = await stored(db, "heartbeat")
        assert beat.status == "pending" and beat.run_at == START + timedelta(seconds=HEARTBEAT_EVERY_S)
        clock.advance(HEARTBEAT_EVERY_S * 3 + 10)  # the worker was off for a while: no burst of old runs
        assert await jobs.run_due() == 1
        assert (await stored(db, "heartbeat")).run_at == START + timedelta(seconds=HEARTBEAT_EVERY_S * 4)

        await jobs.schedule("tick", job_id="tick", every_s=600, max_attempts=1)
        await jobs.run_due()
        tick = await stored(db, "tick")
        assert tick.status == "pending" and tick.attempts == 0, "a recurring job never ends"
        assert tick.run_at == clock.now + timedelta(seconds=600) and tick.last_error is not None

    run_db(mongo_db_name, go)


def test_the_worker_loop_stops_when_asked(mongo_db_name: str) -> None:
    clock = FakeClock()

    async def go(db: Db) -> None:
        stop = asyncio.Event()

        async def beat(job: Job, ctx: JobContext) -> None:
            stop.set()

        jobs = runner(db, clock, {"heartbeat": beat})
        await jobs.schedule_recurring()
        await asyncio.wait_for(work(jobs, stop, poll_s=0.01), timeout=5)
        assert (await stored(db, "heartbeat")).done_at == START

    run_db(mongo_db_name, go)


def test_backoff_and_next_turn() -> None:
    assert [backoff(n, base_s=30, max_s=3600).total_seconds() for n in (1, 2, 3, 8, 20)] == [
        30,
        60,
        120,
        3600,
        3600,
    ]
    job = Job(id="j", kind="tick", run_at=START, every_s=60)
    assert next_turn(job, START) == START + timedelta(seconds=60)
    assert next_turn(job, START + timedelta(seconds=150)) == START + timedelta(seconds=180)
    assert next_turn(job, START - timedelta(seconds=5)) == START + timedelta(seconds=60)
    assert next_turn(Job(id="o", kind="tick"), START) is None
