"""Village Missions are employer jobs (posted by WhatsApp voice note): a student says they are interested,
the employer gets their details and accepts or declines, the student sends a photo of the work, the Proof
Checker advises, and the employer confirms. A confirmed job is a Proof of Skill on the Kaabil Card.

Guardrails:
- numbers are shared only after the employer accepts
- the employer gets the student's first name, class or course, place and card skills, never more
- the Proof Checker only advises; the employer decides
- proof photos are shown only to the student and the employer, never traced, removed with the profile
- Kaabil holds no money for these jobs: nothing goes in the ledger

Messages to the employer go through the notification service on the `whatsapp` channel; until a WhatsApp
sender is set up they wait as queued, and the employer sees everything in the app.
"""

from __future__ import annotations

from kaabil.core.http import ApiError
from kaabil.dto.jobs import HireOut, ProofSentOut, StudentJobOut
from kaabil.dto.missions import SkillProofOut
from kaabil.integrations.agents.proof import PhotoError, VisionApi, check_photo, hash_distance, read_photo
from kaabil.models import EmployerJob, JobHire, Profile, User
from kaabil.repositories.employer_job_repository import EmployerJobRepository
from kaabil.repositories.job_hire_repository import JobHireRepository
from kaabil.repositories.mission_repository import MissionRepository, SeenPhoto
from kaabil.repositories.mongo import Db
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.mission_service import (
    MAX_PHOTO_BYTES,
    PhoneSpot,
    Place,
    place_verdict,
    time_verdict,
    usable_phone,
)
from kaabil.services.notification_service import NotificationService, make_notification_service
from kaabil.services.teacher_service import student_name
from kaabil.shared.common import utcnow
from kaabil.shared.geo import GeoPoint, km_between
from kaabil.shared.jobs import ConfirmedJob, HireDecision, HireStatus, ProofDecision
from kaabil.shared.missions import REUSE_DISTANCE, PlaceFrom, ProofCheck, ReusedFrom

ANSWERED = frozenset({"accepted", "proof_sent", "redo", "confirmed"})
"""Statuses after the employer said yes: both sides may see each other's number."""


def reuse_of(photo_hash: str, hire: JobHire, student_id: str, seen: list[SeenPhoto]) -> ReusedFrom | None:
    """Whose earlier photo this one matches (missions and jobs), most serious first; None when new."""
    near = [p for p in seen if hash_distance(photo_hash, p.photo_hash) <= REUSE_DISTANCE]
    if any(p.student_id != student_id for p in near):
        return "other_student"
    sent_back = hire.photo_hash if hire.status == "redo" else None
    if sent_back and hash_distance(photo_hash, sent_back) <= REUSE_DISTANCE:
        return "own_redo"
    return "own_other_mission" if near else None


def _job_title(job: EmployerJob) -> str:
    return job.details.role or "Job"


def _employer_name(job: EmployerJob, employer: User | None) -> str:
    return job.details.shop or (employer.name if employer else "") or "The employer"


def job_place(
    job: EmployerJob, lat: float | None, lng: float | None, accuracy_m: float | None, phone: PhoneSpot | None
) -> Place:
    """Where the photo was taken against the vacancy's point: the photo's GPS, else the phone's. A
    vacancy with no point (an older voice note) cannot be checked, so the place stays not sure."""
    source: PlaceFrom
    if lat is not None and lng is not None:
        spot, accuracy, source = GeoPoint.at(lat, lng), accuracy_m, "photo"
    elif phone is not None:
        spot, accuracy, source = GeoPoint.at(phone.lat, phone.lng), phone.accuracy_m, "phone"
    else:
        return Place()
    if job.point is None:
        return Place(source=source)
    metres = km_between(spot, job.point) * 1000
    return Place(
        verdict=place_verdict(metres, job.radius_m, accuracy, source),
        source=source,
        village=job.details.village,
        distance_m=round(metres),
        radius_m=job.radius_m,
    )


class JobHireService:
    def __init__(
        self,
        hires: JobHireRepository,
        jobs: EmployerJobRepository,
        missions: MissionRepository,
        users: UserRepository,
        profiles: ProfileRepository,
        notes: NotificationService,
        vision: VisionApi | None = None,
    ) -> None:
        self._hires = hires
        self._jobs = jobs
        self._missions = missions
        self._users = users
        self._profiles = profiles
        self._notes = notes
        self._vision = vision

    async def _job(self, job_id: str) -> EmployerJob | None:
        found = await self._jobs.list_jobs({"_id": job_id})
        return found[0] if found else None

    # ------------------------------------------------------------ student

    async def feed(self, student_id: str) -> list[StudentJobOut]:
        """Open vacancies, and closed ones the student was accepted for (newest first)."""
        mine = await self._hires.of_student(student_id)
        # A closed vacancy stays for students the employer already accepted: they can still send proof.
        accepted_for = [job_id for job_id, h in mine.items() if h.status in ANSWERED]
        jobs = await self._jobs.list_jobs(
            {"$or": [{"status": "published"}, {"_id": {"$in": accepted_for}, "status": "closed"}]}
        )
        owners = {j.owner_id for j in jobs if j.id in mine and mine[j.id].status in ANSWERED}
        employers = {u.id: u for u in [await self._users.get(o) for o in owners] if u is not None}
        out = []
        for job in jobs:
            try:
                details = ConfirmedJob.model_validate(job.details.model_dump())
            except ValueError:
                continue
            hire = mine.get(job.id)
            answered = hire is not None and hire.status in ANSWERED
            employer = employers.get(job.owner_id) if answered else None
            out.append(
                StudentJobOut(
                    id=job.id,
                    details=details,
                    interested=hire is not None,
                    hire_id=hire.id if hire else None,
                    hire_status=hire.status if hire else None,
                    employer_name=_employer_name(job, employer) if answered else None,
                    employer_phone=employer.phone if employer else None,
                    employer_note=hire.employer_note if hire and hire.status == "redo" else None,
                )
            )
        return out

    async def interest(self, student_id: str, job_id: str) -> None:
        """I'm interested: the employer gets the student's details (in the app, and on WhatsApp)."""
        job = await self._job(job_id)
        if job is None or job.status != "published":
            raise ApiError(404, "job_unavailable", "This vacancy is no longer open")
        await self._jobs.interest(student_id, job_id)
        hire, new = await self._hires.interest(job_id, student_id, job.owner_id)
        if new:
            await self._tell_employer(job, hire, "job.interest")

    async def submit(
        self, student_id: str, job_id: str, data: bytes, phone: PhoneSpot | None = None
    ) -> ProofSentOut:
        """A photo of the work. Checked, then sent to the employer, who confirms or asks for another."""
        if len(data) > MAX_PHOTO_BYTES:
            raise ApiError(413, "photo_too_large", "Photos must be at most 8 MB")
        hire = await self._hires.of_student_job(student_id, job_id)
        job = await self._job(job_id)
        if hire is None or job is None:
            raise ApiError(404, "hire_not_found", "Say you are interested in this job first")
        try:
            photo = read_photo(data)
        except PhotoError as exc:
            raise ApiError(422, "not_a_photo", str(exc)) from exc
        if hire.status == "proof_sent":
            if hire.photo_hash == photo.dhash:  # the same photo again (a retry): nothing changes
                return ProofSentOut(hire_id=hire.id, status=hire.status)
            raise ApiError(409, "waiting_for_employer", "The employer has not checked your last photo yet")
        if hire.status == "confirmed":
            raise ApiError(409, "job_done", "This job is already confirmed")
        if hire.status not in ("accepted", "redo") or hire.accepted_at is None:
            raise ApiError(409, "not_accepted", "The employer has to accept you before you send a photo")

        seen = [
            *await self._missions.similar_photos(photo.dhash, except_task=""),
            *await self._hires.similar_photos(photo.dhash, except_hire=hire.id),
        ]
        reuse = reuse_of(photo.dhash, hire, student_id, seen)
        phone = usable_phone(phone)
        gap = None
        if phone is not None and photo.lat is not None and photo.lng is not None:
            km = km_between(GeoPoint.at(photo.lat, photo.lng), GeoPoint.at(phone.lat, phone.lng))
            gap = round(km * 1000)
        place = job_place(job, photo.lat, photo.lng, photo.gps_accuracy_m, phone)
        role, shop, village = job.details.role or "", job.details.shop or "", job.details.village or ""
        shows = f"The work done for this job: {role} at {shop}, {village}"[:300]
        ai = await check_photo(self._vision, f"{role} at {shop}", shows, photo.jpeg)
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
            taken_at=photo.taken_at,
            time=time_verdict(photo.taken_at, hire.accepted_at, utcnow()),
            camera=photo.meta.camera,
            software=photo.meta.software,
            edited_with=photo.meta.edited_with,
            content_credentials=photo.meta.content_credentials,
            ai_tool=photo.meta.ai_tool,
            ai_size=photo.meta.ai_size,
            looks_ai_made=ai.looks_ai_made if ai else "not_sure",
            ai_clues=ai.ai_clues if ai else "",
        )
        saved = await self._hires.submit(hire.id, student_id, photo.jpeg, photo.dhash, check)
        if saved is None:
            raise ApiError(409, "hire_changed", "This job changed; open it again")
        await self._tell_employer(job, saved, "job.proof", summary=check.summary)
        return ProofSentOut(hire_id=saved.id, status=saved.status)

    async def proofs(self, student_id: str) -> list[SkillProofOut]:
        """Employer-confirmed jobs, oldest first, for the Kaabil Card."""
        out = []
        for hire in await self._hires.confirmed_of(student_id):
            job = await self._job(hire.job_id)
            if job is None:
                continue
            employer = await self._users.get(job.owner_id)
            out.append(
                SkillProofOut(
                    mission_id=f"job_{hire.job_id}",
                    title=_job_title(job),
                    skill=_job_title(job),
                    verified_on=(hire.decided_at or hire.updated_at).date(),
                    confirmed_by=_employer_name(job, employer),
                )
            )
        return out

    async def forget(self, student_id: str) -> None:
        await self._hires.forget_photos(student_id)

    # ------------------------------------------------------------ employer

    async def _require_employer(self, owner: str) -> User:
        user = await self._users.get(owner)
        if not user or user.role != "partner" or user.partner_type != "employer" or user.disabled:
            raise ApiError(403, "employer_required", "Only registered employers may manage vacancies")
        return user

    async def hires(self, owner: str, job_id: str | None = None) -> list[HireOut]:
        """Students for the employer's vacancies, newest first, with what the employer may see."""
        await self._require_employer(owner)
        out = []
        jobs: dict[str, EmployerJob | None] = {}
        for hire in await self._hires.of_employer(owner, job_id):
            if hire.job_id not in jobs:
                jobs[hire.job_id] = await self._job(hire.job_id)
            job = jobs[hire.job_id]
            student = await self._users.get(hire.student_id)
            profile = await self._profiles.get(hire.student_id)
            out.append(self._hire_out(hire, job, student, profile))
        return out

    @staticmethod
    def _hire_out(
        hire: JobHire, job: EmployerJob | None, student: User | None, profile: Profile | None
    ) -> HireOut:
        card = profile.card if profile else None
        return HireOut(
            id=hire.id,
            job_id=hire.job_id,
            role=_job_title(job) if job else "",
            status=hire.status,
            first_name=student_name(student, profile),
            studies=card.studies if card else None,
            place=card.place if card else None,
            skills=[str(s) for s in card.strengths] if card else [],
            phone=student.phone if student and hire.status in ANSWERED else None,
            submitted_at=hire.submitted_at,
            attempts=hire.attempts,
            check=hire.check,
            flags=hire.check.flags() if hire.check else [],
            employer_note=hire.employer_note,
        )

    async def _out_for(self, hire: JobHire, job: EmployerJob) -> HireOut:
        student = await self._users.get(hire.student_id)
        return self._hire_out(hire, job, student, await self._profiles.get(hire.student_id))

    async def _owned(self, owner: str, hire_id: str) -> tuple[JobHire, EmployerJob]:
        await self._require_employer(owner)
        hire = await self._hires.get(hire_id)
        job = await self._job(hire.job_id) if hire else None
        if hire is None or job is None or hire.employer_id != owner:
            raise ApiError(404, "hire_not_found", "No such student for your vacancies")
        return hire, job

    async def decide(self, owner: str, hire_id: str, decision: HireDecision) -> HireOut:
        """Accept (numbers are shared) or decline. Safe to repeat the same answer."""
        hire, job = await self._owned(owner, hire_id)
        status: HireStatus = "accepted" if decision == "accept" else "declined"
        decided = await self._hires.decide(hire_id, owner, status)
        if decided is None:
            if hire.status == status or (status == "accepted" and hire.status in ANSWERED):
                decided = hire
            else:
                raise ApiError(409, "already_answered", "You have already answered this student")
        else:
            await self._tell_student(job, decided, "job.accepted" if status == "accepted" else "job.declined")
        return self._hire_out(
            decided,
            job,
            await self._users.get(decided.student_id),
            await self._profiles.get(decided.student_id),
        )

    async def confirm(self, owner: str, hire_id: str, decision: ProofDecision, note: str | None) -> HireOut:
        """The work is done (Proof of Skill), or a new photo is needed (with a note for the student)."""
        _, job = await self._owned(owner, hire_id)
        note = (note or "").strip() or None
        done = decision == "confirm"
        if not done and note is None:
            raise ApiError(422, "note_needed", "Tell the student what the new photo should show")
        decided = await self._hires.confirm(hire_id, owner, done, note)
        if decided is None:
            raise ApiError(409, "not_waiting", "This photo is not waiting for your check any more")
        await self._tell_student(job, decided, "job.confirmed" if done else "job.redo")
        return self._hire_out(
            decided,
            job,
            await self._users.get(decided.student_id),
            await self._profiles.get(decided.student_id),
        )

    async def photo(self, viewer_id: str, viewer_role: str, hire_id: str) -> bytes:
        """The proof photo, for the student who sent it or the employer of the job only."""
        found = await self._hires.photo(hire_id)
        if found is not None:
            hire, jpeg = found
            if (viewer_role == "student" and hire.student_id == viewer_id) or (
                viewer_role == "partner" and hire.employer_id == viewer_id
            ):
                return jpeg
        raise ApiError(404, "photo_not_found", "No photo")

    # ------------------------------------------------------------ messages

    async def _tell_employer(self, job: EmployerJob, hire: JobHire, text_key: str, summary: str = "") -> None:
        employer = await self._users.get(job.owner_id)
        if employer is None:
            return
        student = await self._users.get(hire.student_id)
        profile = await self._profiles.get(hire.student_id)
        card = profile.card if profile else None
        step = f"{text_key}:{hire.id}" + (f":{hire.attempts}" if text_key == "job.proof" else "")
        await self._notes.notify(
            key=step,
            kind="job",
            channel="whatsapp",
            text_key=text_key,
            values={
                "job_id": job.id,
                "name": student_name(student, profile),
                "studies": (card.studies if card else None) or "studies not given",
                "place": (card.place if card else None) or "place not given",
                "skills": ", ".join(str(s) for s in card.strengths[:4])
                if card and card.strengths
                else "none yet",
                "role": _job_title(job),
                "summary": summary,
            },
            user_id=employer.id,
        )

    async def _tell_student(self, job: EmployerJob, hire: JobHire, text_key: str) -> None:
        employer = await self._users.get(job.owner_id)
        await self._notes.notify(
            key=f"{text_key}:{hire.id}:{hire.attempts}",
            kind="job",
            channel="in_app",
            text_key=text_key,
            values={
                "job_id": job.id,
                "employer": _employer_name(job, employer),
                "role": _job_title(job),
                "phone": (employer.phone if employer else None) or "in Kaabil",
                "note": hire.employer_note or "",
            },
            user_id=hire.student_id,
        )


def make_job_hire_service(db: Db, vision: VisionApi | None = None) -> JobHireService:
    return JobHireService(
        JobHireRepository(db),
        EmployerJobRepository(db),
        MissionRepository(db),
        UserRepository(db),
        ProfileRepository(db),
        make_notification_service(db),
        vision,
    )
