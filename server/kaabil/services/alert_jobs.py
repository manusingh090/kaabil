"""Daily worker jobs that make in-app alerts (4.6 of docs/PLAN_NEXT.md).

Each alert has a key that says exactly what it is about, so running a job twice, or again after a crash,
never makes the same alert twice (the notification service stores each key once). Days are counted in
India time.

- deadline_alerts: for each student's latest Find money check, every scheme they may get (eligible or
  not sure) that closes in 7, 3, 1 or 0 days. Dates come from the scheme catalogue, never from an LLM.
- mission_alerts: Village Missions added after the student signed up, in their district, that they can
  take (they are in a class) and have not taken yet.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import TYPE_CHECKING

from kaabil.models import Job, Mission, Profile, User
from kaabil.repositories.mission_repository import MissionRepository
from kaabil.repositories.place_repository import PlaceRepository
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.repositories.scheme_repository import SchemeRepository
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.notification_service import NotificationService
from kaabil.shared.domain import Studies
from kaabil.shared.schemes import SchemeEntry

if TYPE_CHECKING:  # job_service imports these handlers
    from kaabil.services.job_service import JobContext

log = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30), "IST")
"""India has one time zone and no summer time, so a fixed offset is exact."""

DAILY_AT = time(0, 5)
"""Daily jobs run just after midnight India time, so a "closes today" alert is there all day."""

DEADLINE_DAYS = (0, 1, 3, 7)


def next_daily_run(now: datetime, at: time = DAILY_AT) -> datetime:
    """The next `at` o'clock India time after `now` (today's, if it is still to come)."""
    local = now.astimezone(IST)
    run = datetime.combine(local.date(), at, tzinfo=IST)
    if run <= local:
        run += timedelta(days=1)
    return run.astimezone(now.tzinfo)


def india_today(now: datetime) -> date:
    return now.astimezone(IST).date()


def deadline_bucket(days_left: int) -> int | None:
    """Which of the 7, 3, 1 and 0 day alerts covers `days_left`. A day the worker missed is caught up:
    6 days left is still the 7 day alert (worded with the real 6). None when no alert is due."""
    return next((b for b in DEADLINE_DAYS if b >= days_left), None) if days_left >= 0 else None


def _deadline_text(days_left: int) -> str:
    if days_left == 0:
        return "deadline.today"
    if days_left == 1:
        return "deadline.tomorrow"
    return "deadline.days_left"


async def make_deadline_alerts(
    schemes: SchemeRepository, notifications: NotificationService, now: datetime
) -> int:
    """Store the deadline alerts due today. Returns how many were checked (new or already stored)."""
    today = india_today(now)
    closing: dict[str, tuple[SchemeEntry, int]] = {}
    for scheme in await schemes.catalogue():
        closes_on = scheme.deadline.closes_on
        if closes_on is not None and deadline_bucket((closes_on - today).days) is not None:
            closing[scheme.id] = (scheme, (closes_on - today).days)
    if not closing:
        return 0
    made = 0
    async for check in schemes.checks_with(sorted(closing)):
        for result in check.results:
            if result.scheme_id not in closing or result.status == "not_eligible":
                continue
            scheme, days_left = closing[result.scheme_id]
            closes_on = scheme.deadline.closes_on
            assert closes_on is not None
            await notifications.notify(
                key=f"deadline:{scheme.id}:{check.student_id}:{closes_on.isoformat()}:"
                f"{deadline_bucket(days_left)}d",
                kind="deadline",
                channel="in_app",
                text_key=_deadline_text(days_left),
                values={
                    "scheme": scheme.short_name or scheme.name,
                    "scheme_id": scheme.id,
                    "days": days_left,
                    "closes_on": closes_on.strftime("%d/%m/%Y"),
                },
                user_id=check.student_id,
            )
            made += 1
    log.info("deadline alerts: %d for %d closing schemes", made, len(closing))
    return made


async def deadline_alerts(job: Job, ctx: JobContext) -> None:
    await make_deadline_alerts(SchemeRepository(ctx.db), ctx.notifications, ctx.now)


NEW_MISSION_DAYS = 14
"""A mission counts as new for this long after the seed adds it; older ones are only in the list."""

STUDENT_BATCH = 200


@dataclass(frozen=True)
class MissionAlertSources:
    missions: MissionRepository
    places: PlaceRepository
    users: UserRepository
    profiles: ProfileRepository


def home_district(user: User, profile: Profile | None) -> str | None:
    """The student's district: the confirmed one on their profile, else the one on their account."""
    if profile is not None:
        district = Studies.from_facts(profile.facts).district
        if district:
            return district
    return user.place.district or None


async def make_mission_alerts(
    sources: MissionAlertSources, notifications: NotificationService, now: datetime
) -> int:
    """Store an alert for each new mission a student can take in their district. Returns how many were
    checked (new or already stored). A mission with no site on the map is open to every district."""
    fresh = await sources.missions.added_since(now - timedelta(days=NEW_MISSION_DAYS))
    if not fresh:
        return 0
    sites = await sources.places.mission_districts([m.id for m in fresh])
    newest = max(m.added_at for m in fresh if m.added_at is not None)
    made = 0
    batch: list[User] = []

    async def flush() -> int:
        ids = [u.id for u in batch]
        profiles = await sources.profiles.many(ids)
        taken: dict[str, set[str]] = {}
        for task in await sources.missions.tasks_of_many(ids):
            taken.setdefault(task.student_id, set()).add(task.mission_id)
        count = 0
        for user in batch:
            district = await _canonical(sources.places, home_district(user, profiles.get(user.id)))
            for mission in fresh:
                if _fits(mission, user, district, sites, taken.get(user.id, set())):
                    await notifications.notify(
                        key=f"mission:{mission.id}:{user.id}",
                        kind="mission",
                        channel="in_app",
                        text_key="mission.new",
                        values={"mission_id": mission.id, "pay": mission.entry.pay.student},
                        user_id=user.id,
                    )
                    count += 1
        batch.clear()
        return count

    async for user in sources.users.class_students_since(newest):
        batch.append(user)
        if len(batch) >= STUDENT_BATCH:
            made += await flush()
    if batch:
        made += await flush()
    log.info("mission alerts: %d for %d new missions", made, len(fresh))
    return made


async def _canonical(places: PlaceRepository, district: str | None) -> str | None:
    """The gazetteer's name for a district the student said in their own words (or an alias)."""
    if not district:
        return None
    found = await places.district(district)
    return (found.name if found else district).casefold()


def _fits(
    mission: Mission, user: User, district: str | None, sites: dict[str, set[str]], taken: set[str]
) -> bool:
    if mission.id in taken or mission.added_at is None or user.created_at >= mission.added_at:
        return False
    where = sites.get(mission.id)
    return where is None or (district is not None and district in where)


async def mission_alerts(job: Job, ctx: JobContext) -> None:
    sources = MissionAlertSources(
        MissionRepository(ctx.db), PlaceRepository(ctx.db), UserRepository(ctx.db), ProfileRepository(ctx.db)
    )
    await make_mission_alerts(sources, ctx.notifications, ctx.now)
