"""The background worker. Run from server/: uv run --env-file .env python -m kaabil.worker

It claims due jobs from the `jobs` collection and runs them (see `services/job_service.py`). Several
workers can run at once; a lease keeps each job to one of them. SIGINT or SIGTERM lets the running job
finish, then the worker stops.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import signal

from kaabil.core.config import Settings, load_settings
from kaabil.repositories.mongo import connect, ensure_indexes
from kaabil.services.job_service import Clock, JobRunner, make_job_runner
from kaabil.services.notification_service import make_notification_service, push_client
from kaabil.shared.common import utcnow

log = logging.getLogger("kaabil.worker")

POLL_S = 5.0


async def work(runner: JobRunner, stop: asyncio.Event, *, poll_s: float = POLL_S) -> None:
    """Run due jobs until `stop` is set; wait `poll_s` (or until stopped) when none is due."""
    while not stop.is_set():
        try:
            if await runner.run_one():
                continue
        except Exception:  # MongoDB unreachable for a moment: wait and try again, do not die
            log.exception("could not claim or record a job")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=poll_s)


async def run_worker(settings: Settings, stop: asyncio.Event, *, clock: Clock = utcnow) -> None:
    client = connect(settings.mongo_url)
    try:
        db = client[settings.mongo_db]
        await ensure_indexes(db)
        async with push_client(settings.fcm) as push:
            if push is None:
                log.info("FCM is not configured: push notifications are skipped")
            runner = make_job_runner(db, make_notification_service(db, push), clock=clock)
            await runner.schedule_recurring()
            log.info("worker started")
            await work(runner, stop)
    finally:
        await client.close()
        log.info("worker stopped")


async def _main() -> None:
    settings = load_settings()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    await run_worker(settings, stop)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    asyncio.run(_main())
