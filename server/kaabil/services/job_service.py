"""Background jobs: the handlers by kind, and the runner the worker (`python -m kaabil.worker`) loops on.

A handler is `async def handler(job, ctx) -> None`; raising means the run failed. The runner claims one
due job under a lease (two workers never run the same job), runs its handler with a time limit shorter
than the lease, then records the result: done, the next turn of a recurring job, a retry after a growing
wait (30 s, 60 s, 120 s... up to an hour), or failed after `max_attempts`.

The clock is passed in, so tests run the runner on a fake clock.
"""

from __future__ import annotations

import asyncio
import logging
import math
import secrets
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from kaabil.models import Job
from kaabil.repositories.job_repository import JobRepository
from kaabil.repositories.mongo import Db
from kaabil.services.alert_jobs import deadline_alerts, mission_alerts, next_daily_run
from kaabil.services.notification_service import NotificationService
from kaabil.shared.common import utcnow

log = logging.getLogger(__name__)

Clock = Callable[[], datetime]

HEARTBEAT_EVERY_S = 300


@dataclass(frozen=True)
class JobContext:
    """What handlers may use. Later phases add what their jobs need (deadline alerts, summaries...)."""

    db: Db
    notifications: NotificationService
    now: datetime


Handler = Callable[[Job, JobContext], Awaitable[None]]


async def heartbeat(job: Job, ctx: JobContext) -> None:
    """Harmless proof that the worker runs: one log line."""
    log.info("heartbeat at %s", ctx.now.isoformat())


HANDLERS: Mapping[str, Handler] = {
    "heartbeat": heartbeat,
    "deadline_alerts": deadline_alerts,
    "mission_alerts": mission_alerts,
}

DAY_S = 86_400


@dataclass(frozen=True)
class Recurring:
    """A job scheduled at every worker start; scheduling again changes nothing (stable id)."""

    job_id: str
    kind: str
    every_s: int
    first_run: Callable[[datetime], datetime] | None = None
    """When the very first run is, from now; None runs it at once."""


RECURRING: tuple[Recurring, ...] = (
    Recurring("heartbeat", "heartbeat", HEARTBEAT_EVERY_S),
    Recurring("deadline_alerts", "deadline_alerts", DAY_S, next_daily_run),
    Recurring("mission_alerts", "mission_alerts", DAY_S, next_daily_run),
)


def backoff(attempt: int, *, base_s: float, max_s: float) -> timedelta:
    """Wait before retry number `attempt` (1, 2, 3...): base, 2 x base, 4 x base..., at most max_s."""
    return timedelta(seconds=min(max_s, base_s * 2 ** max(0, attempt - 1)))


def next_turn(job: Job, now: datetime) -> datetime | None:
    """A recurring job's next run time, kept on its own rhythm and never in the past; None for a one-off."""
    if job.every_s is None:
        return None
    every = timedelta(seconds=job.every_s)
    if job.run_at > now:
        return job.run_at + every
    missed = math.floor((now - job.run_at) / every)
    return job.run_at + (missed + 1) * every


class JobRunner:
    def __init__(
        self,
        jobs: JobRepository,
        handlers: Mapping[str, Handler],
        context: Callable[[datetime], JobContext],
        *,
        clock: Clock = utcnow,
        lease_s: float = 300.0,
        timeout_s: float = 240.0,
        backoff_base_s: float = 30.0,
        backoff_max_s: float = 3600.0,
    ) -> None:
        if not 0 < timeout_s < lease_s:
            raise ValueError("A job's time limit must be shorter than its lease")
        self._jobs = jobs
        self._handlers = dict(handlers)
        self._context = context
        self._clock = clock
        self._lease_s = lease_s
        self._timeout_s = timeout_s
        self._backoff_base_s = backoff_base_s
        self._backoff_max_s = backoff_max_s

    async def schedule(
        self,
        kind: str,
        *,
        job_id: str | None = None,
        run_at: datetime | None = None,
        payload: dict[str, Any] | None = None,
        every_s: int | None = None,
        max_attempts: int = 5,
    ) -> Job:
        """Add a job. With a stable `job_id` it is added once; calling again returns the stored one."""
        now = self._clock()
        job = Job(
            id=job_id or secrets.token_hex(12),
            kind=kind,
            payload=payload or {},
            run_at=run_at or now,
            every_s=every_s,
            max_attempts=max_attempts,
            created_at=now,
            updated_at=now,
        )
        return await self._jobs.schedule(job)

    async def schedule_recurring(self) -> None:
        now = self._clock()
        for r in RECURRING:
            run_at = r.first_run(now) if r.first_run else None
            await self.schedule(r.kind, job_id=r.job_id, every_s=r.every_s, run_at=run_at)

    async def run_one(self) -> bool:
        """Claim and run one due job. False when none is due."""
        now = self._clock()
        job = await self._jobs.claim(secrets.token_hex(16), now=now, lease_s=self._lease_s)
        if job is None:
            return False
        handler = self._handlers.get(job.kind)
        error: str | None = None
        if handler is None:
            error = f"no handler for job kind {job.kind!r}"
        else:
            try:
                await asyncio.wait_for(handler(job, self._context(now)), timeout=self._timeout_s)
            except TimeoutError:
                error = f"timed out after {self._timeout_s:g} s"
            except Exception as exc:
                log.warning("job %s (%s) failed", job.id, job.kind, exc_info=True)
                error = f"{type(exc).__name__}: {exc}"
        done = self._clock()
        if error is None:
            kept = await self._jobs.finish(job, now=done, next_run_at=next_turn(job, done))
        elif job.attempts >= job.max_attempts:
            log.error("job %s (%s) gave up after %d attempts: %s", job.id, job.kind, job.attempts, error)
            kept = await self._jobs.give_up(job, error, now=done, next_run_at=next_turn(job, done))
        else:
            wait = backoff(job.attempts, base_s=self._backoff_base_s, max_s=self._backoff_max_s)
            kept = await self._jobs.retry(job, error, now=done, run_at=done + wait)
        if not kept:
            log.warning("job %s ran past its lease; its result was not saved", job.id)
        return True

    async def run_due(self, limit: int = 100) -> int:
        """Run due jobs one after another, at most `limit`. Returns how many ran."""
        ran = 0
        while ran < limit and await self.run_one():
            ran += 1
        return ran


def make_job_runner(
    db: Db,
    notifications: NotificationService,
    *,
    clock: Clock = utcnow,
    handlers: Mapping[str, Handler] | None = None,
) -> JobRunner:
    return JobRunner(
        JobRepository(db),
        HANDLERS if handlers is None else handlers,
        lambda now: JobContext(db=db, notifications=notifications, now=now),
        clock=clock,
    )
