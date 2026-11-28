"""Signed WhatsApp intake and role-scoped employer and student job endpoints."""

from typing import Annotated

from fastapi import APIRouter, File, Form, Header, Query, Request, Response, UploadFile
from fastapi.responses import JSONResponse

from kaabil.controllers.deps import (
    Hires,
    Jobs,
    Partner,
    ReaderLang,
    Student,
    StudentOrPartner,
    Texts,
    in_reader_lang,
)
from kaabil.core.http import ERRORS, ApiError, roles
from kaabil.dto.jobs import (
    EmployerJobOut,
    HireDecisionIn,
    HireOut,
    ProofDecisionIn,
    ProofSentOut,
    StudentJobOut,
)
from kaabil.services.mission_service import MAX_PHOTO_BYTES, PhoneSpot
from kaabil.shared.common import ObjectIdStr
from kaabil.shared.jobs import MAX_MEDIA_BYTES, ConfirmedJob

router = APIRouter(tags=["employer jobs"], responses=ERRORS)
webhook_router = APIRouter(tags=["WhatsApp intake"], responses=ERRORS)


@webhook_router.post("/webhooks/twilio/whatsapp", status_code=204, openapi_extra=roles("public"))
async def receive_whatsapp(
    request: Request,
    jobs: Jobs,
    x_twilio_signature: Annotated[str, Header()] = "",
) -> Response:
    """Accept a Twilio-signed form and return as soon as the voice note is durably queued."""
    if request.headers.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded":
        raise ApiError(415, "invalid_form", "Expected a Twilio form")
    form = await request.form()
    params = {key: val for key, val in form.multi_items() if isinstance(val, str)}
    if len(params) != len(form.multi_items()):
        raise ApiError(400, "invalid_form", "Unexpected duplicate or non-text form field")
    await jobs.receive(params, x_twilio_signature)
    return Response(status_code=204)


@router.get("/employer/jobs", response_model=list[EmployerJobOut], openapi_extra=roles("partner"))
async def employer_jobs(me: Partner, jobs: Jobs) -> list[EmployerJobOut]:
    return await jobs.mine(me.id)


@router.post("/employer/jobs/{job_id}/audio", status_code=204, openapi_extra=roles("partner"))
async def attach_job_audio(
    job_id: ObjectIdStr, me: Partner, jobs: Jobs, audio: Annotated[UploadFile, File()]
) -> Response:
    """Process the employer's local copy when a WhatsApp draft has no transcript."""
    data = await audio.read(MAX_MEDIA_BYTES + 1)
    if not data:
        raise ApiError(422, "audio_empty", "Choose a recording first.")
    if len(data) > MAX_MEDIA_BYTES:
        raise ApiError(413, "audio_too_large", "Choose a recording of at most 8 MB.")
    await jobs.attach_audio(me.id, job_id, data)
    return Response(status_code=204)


@router.post("/employer/jobs/{job_id}/publish", response_model=EmployerJobOut, openapi_extra=roles("partner"))
async def publish_job(job_id: ObjectIdStr, body: ConfirmedJob, me: Partner, jobs: Jobs) -> EmployerJobOut:
    return await jobs.publish(me.id, job_id, body)


@router.post("/employer/jobs/{job_id}/close", status_code=204, openapi_extra=roles("partner"))
async def close_job(job_id: ObjectIdStr, me: Partner, jobs: Jobs) -> Response:
    await jobs.close(me.id, job_id)
    return Response(status_code=204)


@router.get("/jobs", response_model=list[StudentJobOut], openapi_extra=roles("student"))
async def available_jobs(me: Student, hires: Hires, texts: Texts, lang: ReaderLang = None) -> JSONResponse:
    """Village Missions: open vacancies, and every vacancy the student is already part of, with where
    it stands. The employer's name and number show only after they accept."""
    return await in_reader_lang(texts, await hires.feed(me.id), me.id, lang)


@router.post("/jobs/{job_id}/interest", status_code=204, openapi_extra=roles("student"))
async def express_interest(job_id: ObjectIdStr, me: Student, hires: Hires) -> Response:
    """I'm interested: the employer gets the student's first name, class or course, place and Kaabil
    Card skills (in the app, and on WhatsApp once sending is set up). Safe to repeat."""
    await hires.interest(me.id, job_id)
    return Response(status_code=204)


@router.post("/jobs/{job_id}/proof", response_model=ProofSentOut, openapi_extra=roles("student"))
async def send_job_proof(
    job_id: ObjectIdStr,
    me: Student,
    hires: Hires,
    photo: Annotated[UploadFile, File(description="A photo of the work (JPEG or PNG, at most 8 MB)")],
    lat: Annotated[float | None, Form(ge=-90, le=90, description="The phone's latitude when sending")] = None,
    lng: Annotated[float | None, Form(ge=-180, le=180, description="The phone's longitude")] = None,
    accuracy_m: Annotated[float | None, Form(ge=0, le=100_000)] = None,
) -> ProofSentOut:
    """After the employer accepts: a photo of the work. The Proof Checker advises, then the employer
    confirms or asks for a new photo. Sending the same photo again while it waits is a safe retry."""
    if (lat is None) != (lng is None):
        raise ApiError(422, "location_incomplete", "Send both lat and lng, or neither")
    data = await photo.read(MAX_PHOTO_BYTES + 1)
    phone = PhoneSpot(lat, lng, accuracy_m) if lat is not None and lng is not None else None
    return await hires.submit(me.id, job_id, data, phone)


@router.get("/employer/hires", response_model=list[HireOut], openapi_extra=roles("partner"))
async def employer_hires(
    me: Partner,
    hires: Hires,
    texts: Texts,
    job_id: Annotated[ObjectIdStr | None, Query()] = None,
    lang: ReaderLang = None,
) -> JSONResponse:
    """Students for your vacancies (or one vacancy), newest first: details, your answer, the proof
    photo's check. A student's number shows only after you accept."""
    return await in_reader_lang(texts, await hires.hires(me.id, job_id), me.id, lang)


@router.post("/employer/hires/{hire_id}/decide", response_model=HireOut, openapi_extra=roles("partner"))
async def decide_hire(hire_id: ObjectIdStr, body: HireDecisionIn, me: Partner, hires: Hires) -> HireOut:
    """Accept (you and the student see each other's number) or decline."""
    return await hires.decide(me.id, hire_id, body.decision)


@router.post("/employer/hires/{hire_id}/confirm", response_model=HireOut, openapi_extra=roles("partner"))
async def confirm_hire(hire_id: ObjectIdStr, body: ProofDecisionIn, me: Partner, hires: Hires) -> HireOut:
    """The work is done (a Proof of Skill on the student's card), or ask for a new photo with a note."""
    return await hires.confirm(me.id, hire_id, body.decision, body.note)


@router.get(
    "/hires/{hire_id}/photo",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}, "description": "The proof photo"}},
    openapi_extra=roles("student", "partner"),
)
async def hire_photo(hire_id: ObjectIdStr, me: StudentOrPartner, hires: Hires) -> Response:
    """The proof photo: only for the student who sent it and the employer of the job (404 otherwise)."""
    jpeg = await hires.photo(me.id, me.role, hire_id)
    return Response(content=jpeg, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=300"})
