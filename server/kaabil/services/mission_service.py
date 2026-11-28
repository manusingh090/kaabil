"""Village Missions: a student takes on a real village task, sends a photo, the Proof Checker advises,
the teacher signs, and the CSR money is recorded in the ledger (₹70 student, ₹10 teacher, ₹20 Kaabil).

Guardrails (docs/KAABIL.md, Proof Checker):
- the teacher always decides; the AI and the code checks only advise
- photos are shown only to the student and their teacher, and never sent to traces
- a reused photo is flagged (perceptual hash), saying whose it was
- the place is checked against the mission's sites (the photo's GPS, else the phone's location)
- a student not known to be 18 or over has their share held for a guardian
- amounts come from the catalogue in MongoDB, never from an LLM
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from kaabil.core.http import ApiError
from kaabil.dto.missions import (
    EarningsOut,
    MissionDecisionIn,
    MissionDecisionOut,
    MissionOut,
    MissionReviewOut,
    MissionsOut,
    ProofSent,
    SkillProofOut,
)
from kaabil.integrations.agents.proof import (
    Photo,
    PhotoError,
    VisionApi,
    check_photo,
    hash_distance,
    read_photo,
)
from kaabil.models import Alert, LedgerEntry, Mission, MissionSite, MissionTask, Profile, SchoolClass, User
from kaabil.repositories.alert_repository import AlertRepository
from kaabil.repositories.class_repository import ClassRepository
from kaabil.repositories.mission_repository import MissionRepository, SeenPhoto
from kaabil.repositories.mongo import Db, new_id
from kaabil.repositories.place_repository import PlaceRepository
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.teacher_service import student_name
from kaabil.shared.common import Lang, Verdict, utcnow
from kaabil.shared.geo import GeoPoint, km_between
from kaabil.shared.missions import REUSE_DISTANCE, PlaceFrom, ProofCheck, ReusedFrom

MAX_PHOTO_BYTES = 8 * 1024 * 1024
TIME_GRACE = timedelta(hours=1)
"""A photo taken up to an hour before the student tapped "I'll do it" still counts."""
VILLAGE_RADIUS_M = 1000
"""A site whose point is only the village centre (approximate) counts a photo anywhere in the village."""
MAX_PHOTO_ACCURACY_M = 100
"""At most this much of the photo's own GPS accuracy is added to a site's radius."""
MAX_PHONE_ACCURACY_M = 2000
"""A phone location less sure than this is not used for the place."""


@dataclass(frozen=True)
class PhoneSpot:
    """The phone's location when the proof was sent (the app asks; the student can say no)."""

    lat: float
    lng: float
    accuracy_m: float | None = None


@dataclass(frozen=True)
class Place:
    verdict: Verdict = "not_sure"
    source: PlaceFrom | None = None
    village: str | None = None
    distance_m: int | None = None
    radius_m: int | None = None
    approximate: bool = False


def site_radius(site: MissionSite) -> int:
    """How far from the site's point still counts as there."""
    return max(site.radius_m, VILLAGE_RADIUS_M) if site.approximate else site.radius_m


def place_verdict(distance_m: float, radius_m: int, accuracy_m: float | None, source: PlaceFrom) -> Verdict:
    """met within the radius, widened by the location's own accuracy (capped); not_met beyond it."""
    cap = MAX_PHOTO_ACCURACY_M if source == "photo" else MAX_PHONE_ACCURACY_M
    slack = min(accuracy_m or 0.0, cap)
    return "met" if distance_m <= radius_m + slack else "not_met"


def usable_phone(phone: PhoneSpot | None) -> PhoneSpot | None:
    if phone is None or (phone.accuracy_m is not None and phone.accuracy_m > MAX_PHONE_ACCURACY_M):
        return None
    return phone


def reused_from(
    photo_hash: str, task: MissionTask, student_id: str, seen: list[SeenPhoto]
) -> ReusedFrom | None:
    """Whose earlier photo this one matches, most serious first; None when it is new."""
    near = [p for p in seen if hash_distance(photo_hash, p.photo_hash) <= REUSE_DISTANCE]
    if any(p.student_id != student_id for p in near):
        return "other_student"
    if (
        task.status == "redo"
        and task.photo_hash
        and hash_distance(photo_hash, task.photo_hash) <= REUSE_DISTANCE
    ):
        return "own_redo"
    if near:
        return "own_other_mission"
    return None


def is_adult(user: User | None, profile: Profile | None, now: datetime) -> bool:
    """True only when the student is known to be 18 or over (a confirmed age, or a birth year that
    leaves no doubt). Unknown counts as a minor: their share is held for a guardian."""
    if profile is not None:
        for fact in profile.facts:
            if fact.key == "age" and fact.confirmed and isinstance(fact.value, int):
                return fact.value >= 18
    if user is not None and user.birth_year is not None:
        return now.year - user.birth_year - 1 >= 18
    return False


def time_verdict(taken_at: datetime | None, accepted_at: datetime, now: datetime) -> Verdict:
    if taken_at is None:
        return "not_sure"
    accepted = accepted_at if accepted_at.tzinfo else accepted_at.replace(tzinfo=UTC)
    return "met" if accepted - TIME_GRACE <= taken_at <= now + timedelta(minutes=10) else "not_met"


class MissionService:
    def __init__(
        self,
        missions: MissionRepository,
        users: UserRepository,
        classes: ClassRepository,
        profiles: ProfileRepository,
        alerts: AlertRepository,
        places: PlaceRepository,
        vision: VisionApi | None = None,
    ) -> None:
        self._missions = missions
        self._users = users
        self._classes = classes
        self._profiles = profiles
        self._alerts = alerts
        self._places = places
        self._vision = vision

    @staticmethod
    def _out(mission: Mission, task: MissionTask | None, lang: Lang) -> MissionOut:
        e = mission.entry
        return MissionOut(
            id=e.id,
            title=e.title.get(lang),
            why=e.why.get(lang),
            steps=[s.get(lang) for s in e.steps],
            skill=e.skill.get(lang),
            pay=e.pay,
            funded_by=e.funded_by,
            minutes=e.minutes,
            task_id=task.id if task else None,
            status=task.status if task else None,
            teacher_note=task.teacher_note if task and task.status == "redo" else None,
            submitted_at=task.submitted_at if task else None,
        )

    async def _teacher_of(self, user: User | None) -> SchoolClass | None:
        if user is None or not user.class_id:
            return None
        return await self._classes.get(user.class_id)

    async def _earnings(self, student_id: str) -> EarningsOut:
        entries = await self._missions.ledger_of(student_id)
        return EarningsOut(
            approved=sum(e.payee == "student" for e in entries),
            owed=sum(e.rupees for e in entries if e.payee == "student" and e.status == "owed"),
            held_for_guardian=sum(e.rupees for e in entries if e.status == "held_for_guardian"),
        )

    # ------------------------------------------------------------ student

    async def list_for(self, student_id: str, lang: Lang) -> MissionsOut:
        user = await self._users.get(student_id)
        tasks = {t.mission_id: t for t in await self._missions.tasks_of(student_id)}
        catalogue = {m.id: m for m in await self._missions.active()}
        # A mission switched off later still shows if the student has a task for it.
        missing = [mid for mid in tasks if mid not in catalogue]
        catalogue.update(await self._missions.by_ids(missing) if missing else {})
        order = {"redo": 0, "accepted": 1, "submitted": 2, "approved": 3}
        mine = sorted(
            (m for m in catalogue.values() if m.id in tasks), key=lambda m: order[tasks[m.id].status]
        )
        open_ = [m for m in catalogue.values() if m.id not in tasks and m.active]
        return MissionsOut(
            in_class=await self._teacher_of(user) is not None,
            earnings=await self._earnings(student_id),
            missions=[self._out(m, tasks.get(m.id), lang) for m in [*mine, *open_]],
        )

    async def _mission(self, mission_id: str) -> Mission:
        mission = await self._missions.get(mission_id)
        if mission is None or not mission.active:
            raise ApiError(404, "mission_not_found", "No such mission")
        return mission

    async def accept(self, student_id: str, mission_id: str, lang: Lang) -> MissionOut:
        """Take the mission on. Needs a class: the student's teacher signs the proof. Safe to repeat."""
        mission = await self._mission(mission_id)
        school_class = await self._teacher_of(await self._users.get(student_id))
        if school_class is None:
            raise ApiError(
                409, "join_class_first", "Join your class first: your teacher checks every mission"
            )
        task = await self._missions.accept(student_id, mission.id, school_class.teacher_id)
        return self._out(mission, task, lang)

    async def _place(self, mission_id: str, photo: Photo, phone: PhoneSpot | None) -> Place:
        """Where it was taken against this mission's nearest site: the photo's GPS, else the phone's."""
        source: PlaceFrom
        if photo.lat is not None and photo.lng is not None:
            point, accuracy, source = GeoPoint.at(photo.lat, photo.lng), photo.gps_accuracy_m, "photo"
        elif phone is not None:
            point, accuracy, source = GeoPoint.at(phone.lat, phone.lng), phone.accuracy_m, "phone"
        else:
            return Place()
        found = await self._places.nearest_mission_site(mission_id, point)
        if found is None:  # no place is set for this mission yet
            return Place(source=source)
        site, metres = found
        radius = site_radius(site)
        return Place(
            verdict=place_verdict(metres, radius, accuracy, source),
            source=source,
            village=site.village,
            distance_m=round(metres),
            radius_m=radius,
            approximate=site.approximate,
        )

    async def submit(
        self, student_id: str, mission_id: str, data: bytes, phone: PhoneSpot | None = None
    ) -> ProofSent:
        """The photo proof. Checked, then sent to the teacher, who approves or asks for a new one."""
        if len(data) > MAX_PHOTO_BYTES:
            raise ApiError(413, "photo_too_large", "Photos must be at most 8 MB")
        mission = await self._mission(mission_id)
        school_class = await self._teacher_of(await self._users.get(student_id))
        if school_class is None:
            raise ApiError(
                409, "join_class_first", "Join your class first: your teacher checks every mission"
            )
        try:
            photo = read_photo(data)
        except PhotoError as exc:
            raise ApiError(422, "not_a_photo", str(exc)) from exc
        task = await self._missions.accept(student_id, mission.id, school_class.teacher_id)
        if task.status == "submitted":
            if task.photo_hash == photo.dhash:  # the same photo sent again (a retry): nothing changes
                return ProofSent(task_id=task.id, status=task.status, note="Your teacher will check it")
            raise ApiError(409, "waiting_for_teacher", "Your teacher has not checked your last photo yet")
        if task.status == "approved":
            raise ApiError(409, "mission_done", "This mission is already done and signed")

        now = utcnow()
        seen = await self._missions.similar_photos(photo.dhash, except_task=task.id)
        reuse = reused_from(photo.dhash, task, student_id, seen)
        phone = usable_phone(phone)
        place = await self._place(mission.id, photo, phone)
        gap = None
        if phone is not None and photo.lat is not None and photo.lng is not None:
            gap = round(
                km_between(GeoPoint.at(photo.lat, photo.lng), GeoPoint.at(phone.lat, phone.lng)) * 1000
            )
        ai = await check_photo(self._vision, mission.entry.title.en, mission.entry.photo_shows, photo.jpeg)
        check = ProofCheck(
            shows_task=ai.shows_task if ai else "not_sure",
            what_it_shows=ai.what_it_shows if ai else "",
            faces_present=ai.faces_present if ai else False,
            ai_checked=ai is not None,
            reused=reuse is not None,
            reused_from=reuse,
            gps="present" if photo.lat is not None else "missing",
            lat=photo.lat,
            lng=photo.lng,
            gps_accuracy_m=photo.gps_accuracy_m,
            phone_lat=phone.lat if phone else None,
            phone_lng=phone.lng if phone else None,
            phone_accuracy_m=phone.accuracy_m if phone else None,
            phone_gap_m=gap,
            place=place.verdict,
            place_from=place.source,
            site_village=place.village,
            site_distance_m=place.distance_m,
            site_radius_m=place.radius_m,
            site_approximate=place.approximate,
            taken_at=photo.taken_at,
            time=time_verdict(photo.taken_at, task.accepted_at, now),
            camera=photo.meta.camera,
            software=photo.meta.software,
            edited_with=photo.meta.edited_with,
            content_credentials=photo.meta.content_credentials,
            ai_tool=photo.meta.ai_tool,
            ai_size=photo.meta.ai_size,
            looks_ai_made=ai.looks_ai_made if ai else "not_sure",
            ai_clues=ai.ai_clues if ai else "",
        )
        saved = await self._missions.submit(
            task.id, student_id, school_class.teacher_id, photo.jpeg, photo.dhash, check
        )
        if saved is None:  # someone else changed it in between
            raise ApiError(409, "mission_changed", "This mission changed; open it again")
        await self._alerts.add(
            Alert.model_validate(
                {
                    "_id": new_id(),
                    "teacher_id": school_class.teacher_id,
                    "student_id": student_id,
                    "kind": "mission_to_sign",
                    "detail": f'Photo for the mission "{mission.entry.title.en}" waits for your check',
                    "ref_id": task.id,
                }
            )
        )
        return ProofSent(task_id=saved.id, status=saved.status, note="Sent. Your teacher will check it")

    async def proofs(self, student_id: str, lang: Lang) -> list[SkillProofOut]:
        """Teacher-signed Proofs of Skill, oldest first, for the Kaabil Card."""
        tasks = await self._missions.approved_of(student_id)
        missions = await self._missions.by_ids([t.mission_id for t in tasks]) if tasks else {}
        return [
            SkillProofOut(
                mission_id=t.mission_id,
                title=missions[t.mission_id].entry.title.get(lang),
                skill=missions[t.mission_id].entry.skill.get(lang),
                verified_on=(t.decided_at or t.updated_at).date(),
            )
            for t in tasks
            if t.mission_id in missions
        ]

    async def forget(self, student_id: str) -> None:
        """The student deleted their profile: their mission photos go too (the ledger stays for audits)."""
        await self._missions.forget_photos(student_id)

    # ------------------------------------------------------------ photos

    async def photo(self, viewer_id: str, viewer_role: str, task_id: str) -> bytes:
        """The proof photo, for the student who sent it or the teacher of their class only."""
        found = await self._missions.photo(task_id)
        if found is None:
            raise ApiError(404, "photo_not_found", "No photo")
        task, jpeg = found
        if viewer_role == "student" and task.student_id == viewer_id:
            return jpeg
        if viewer_role == "teacher" and task.teacher_id == viewer_id:
            students = await self._students_of(viewer_id)
            if task.student_id in students:
                return jpeg
        raise ApiError(404, "photo_not_found", "No photo")

    # ------------------------------------------------------------ teacher

    async def _students_of(self, teacher_id: str) -> dict[str, User]:
        classes = await self._classes.of_teacher(teacher_id)
        return {u.id: u for u in await self._classes.students([c.id for c in classes])}

    async def to_sign(self, teacher_id: str) -> list[MissionReviewOut]:
        classes = {c.id: c for c in await self._classes.of_teacher(teacher_id)}
        students = {u.id: u for u in await self._classes.students(list(classes))}
        tasks = await self._missions.waiting_for(teacher_id, list(students))
        missions = await self._missions.by_ids([t.mission_id for t in tasks]) if tasks else {}
        out = []
        for t in tasks:
            mission, user = missions.get(t.mission_id), students[t.student_id]
            if mission is None or t.check is None or t.submitted_at is None:
                continue
            school_class = classes.get(user.class_id or "")
            out.append(
                MissionReviewOut(
                    task_id=t.id,
                    student_id=t.student_id,
                    student_name=student_name(user, await self._profiles.get(user.id)),
                    class_name=school_class.name if school_class else "",
                    mission_id=t.mission_id,
                    title=mission.entry.title.en,
                    photo_shows=mission.entry.photo_shows,
                    pay=mission.entry.pay,
                    submitted_at=t.submitted_at,
                    attempts=t.attempts,
                    check=t.check,
                    flags=t.check.flags(),
                )
            )
        return out

    async def decide(self, teacher_id: str, task_id: str, body: MissionDecisionIn) -> MissionDecisionOut:
        """Approve (Proof of Skill and money recorded) or ask for a new photo with a note."""
        task = await self._missions.task_by_id(task_id)
        students = await self._students_of(teacher_id)
        if task is None or task.student_id not in students:
            raise ApiError(404, "task_not_found", "This mission is not from one of your students")
        approve = body.decision == "approve"
        note = (body.note or "").strip() or None
        if not approve and note is None:
            raise ApiError(422, "note_needed", "Tell the student what the new photo should show")
        decided = await self._missions.decide(task_id, teacher_id, approve, note)
        if decided is None:
            raise ApiError(409, "not_waiting", "This photo is not waiting for your check any more")
        await self._alerts.close_ref(teacher_id, task_id, "mission_to_sign")
        if not approve:
            return MissionDecisionOut(task_id=decided.id, status=decided.status)

        mission = await self._missions.get(decided.mission_id)
        assert mission is not None
        pay, funder = mission.entry.pay, mission.entry.funded_by
        adult = is_adult(students[task.student_id], await self._profiles.get(task.student_id), utcnow())
        shares = [
            ("student", task.student_id, pay.student, "owed" if adult else "held_for_guardian"),
            ("teacher", teacher_id, pay.teacher, "owed"),
            ("kaabil", None, pay.kaabil, "fee"),
        ]
        await self._missions.record(
            [
                LedgerEntry.model_validate(
                    {
                        "_id": new_id(),
                        "task_id": decided.id,
                        "mission_id": decided.mission_id,
                        "student_id": decided.student_id,
                        "payee": payee,
                        "payee_id": payee_id,
                        "rupees": rupees,
                        "status": status,
                        "funded_by": funder,
                    }
                )
                for payee, payee_id, rupees, status in shares
            ]
        )
        return MissionDecisionOut(
            task_id=decided.id, status=decided.status, student_rupees=pay.student, teacher_rupees=pay.teacher
        )


def make_mission_service(db: Db, vision: VisionApi | None = None) -> MissionService:
    return MissionService(
        MissionRepository(db),
        UserRepository(db),
        ClassRepository(db),
        ProfileRepository(db),
        AlertRepository(db),
        PlaceRepository(db),
        vision,
    )


async def backfill_photo_bands(db: Db) -> int:
    """Photos stored before the reuse band index get their bands (run at startup; does nothing after)."""
    return await MissionRepository(db).backfill_hash_bands()
