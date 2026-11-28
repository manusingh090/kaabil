from typing import Annotated

from fastapi import APIRouter, File, Form, Path, Query, Response, UploadFile
from fastapi.responses import JSONResponse

from kaabil.controllers.deps import (
    MentorRole,
    Missions,
    ReaderLang,
    Student,
    StudentOrMentor,
    Texts,
    in_reader_lang,
)
from kaabil.core.http import ERRORS, ApiError, roles
from kaabil.dto.missions import (
    MissionDecisionIn,
    MissionDecisionOut,
    MissionOut,
    MissionReviewOut,
    MissionsOut,
    ProofSent,
)
from kaabil.services.mission_service import MAX_PHOTO_BYTES, PhoneSpot
from kaabil.shared.common import Lang

router = APIRouter(tags=["village missions"], responses=ERRORS)

MissionId = Annotated[str, Path(pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$", max_length=64)]
TaskId = Annotated[str, Path(pattern=r"^[0-9a-f]{24}$")]
TextLang = Annotated[Lang, Query(description="Language of the mission texts")]


@router.get("/missions", response_model=MissionsOut, openapi_extra=roles("student"))
async def list_missions(me: Student, missions: Missions, lang: TextLang = "en") -> MissionsOut:
    """The student's own missions first (redo, then in progress, waiting, done), then open ones, with
    what each pays and the student's recorded earnings. Missions need a mentor (`has_mentor`)."""
    return await missions.list_for(me.id, lang)


@router.post("/missions/{mission_id}/accept", response_model=MissionOut, openapi_extra=roles("student"))
async def accept_mission(
    mission_id: MissionId, me: Student, missions: Missions, lang: TextLang = "en"
) -> MissionOut:
    """Take the mission on ("I'll do it"). 409 `join_mentor_first` without a mentor. Safe to repeat."""
    return await missions.accept(me.id, mission_id, lang)


@router.post("/missions/{mission_id}/proof", response_model=ProofSent, openapi_extra=roles("student"))
async def send_proof(
    mission_id: MissionId,
    me: Student,
    missions: Missions,
    photo: Annotated[UploadFile, File(description="The proof photo (JPEG or PNG, at most 8 MB)")],
    lat: Annotated[float | None, Form(ge=-90, le=90, description="The phone's latitude when sending")] = None,
    lng: Annotated[float | None, Form(ge=-180, le=180, description="The phone's longitude")] = None,
    accuracy_m: Annotated[
        float | None, Form(ge=0, le=100_000, description="How sure the phone is of it, in metres")
    ] = None,
) -> ProofSent:
    """Send the photo, with the phone's location if the student allows it. The Proof Checker reads the
    photo's location and time, checks the place against the mission's sites (the photo's GPS, else the
    phone's), flags a reused photo and says whose it was, and the AI says whether it shows the task;
    then the mentor approves or asks for a new photo. Sending the same photo again while it waits is a
    safe retry."""
    if (lat is None) != (lng is None):
        raise ApiError(422, "location_incomplete", "Send both lat and lng, or neither")
    data = await photo.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise ApiError(413, "photo_too_large", "Photos must be at most 8 MB")
    phone = PhoneSpot(lat, lng, accuracy_m) if lat is not None and lng is not None else None
    return await missions.submit(me.id, mission_id, data, phone)


@router.get(
    "/missions/tasks/{task_id}/photo",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}, "description": "The proof photo"}},
    openapi_extra=roles("student", "mentor"),
)
async def proof_photo(task_id: TaskId, me: StudentOrMentor, missions: Missions) -> Response:
    """The proof photo: only for the student who sent it and the mentor who signs it (404 otherwise)."""
    jpeg = await missions.photo(me.id, me.role, task_id)
    return Response(content=jpeg, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=300"})


@router.get("/mentor/missions", response_model=list[MissionReviewOut], openapi_extra=roles("mentor"))
async def missions_to_sign(
    me: MentorRole, missions: Missions, texts: Texts, lang: ReaderLang = None
) -> JSONResponse:
    """Mission photos from the mentor's mentees that wait for a decision, oldest first, each with the
    Proof Checker's advice and the reasons to look closely."""
    return await in_reader_lang(texts, await missions.to_sign(me.id), me.id, lang)


@router.post(
    "/mentor/missions/{task_id}/decide", response_model=MissionDecisionOut, openapi_extra=roles("mentor")
)
async def decide_mission(
    task_id: TaskId, body: MissionDecisionIn, me: MentorRole, missions: Missions
) -> MissionDecisionOut:
    """Approve (the student gets a Proof of Skill on the Kaabil Card; the CSR money is recorded: student,
    mentor, Kaabil) or ask for a new photo with a note. 409 if it no longer waits for this mentor."""
    return await missions.decide(me.id, task_id, body)
