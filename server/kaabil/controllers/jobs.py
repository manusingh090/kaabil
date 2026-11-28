"""Signed WhatsApp intake and role-scoped employer and student job endpoints."""

from typing import Annotated

from fastapi import APIRouter, File, Header, Request, Response, UploadFile

from kaabil.controllers.deps import Jobs, Partner, Student
from kaabil.core.http import ERRORS, ApiError, roles
from kaabil.dto.jobs import EmployerJobOut, StudentJobOut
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
async def available_jobs(me: Student, jobs: Jobs) -> list[StudentJobOut]:
    return await jobs.available(me.id)


@router.post("/jobs/{job_id}/interest", status_code=204, openapi_extra=roles("student"))
async def express_interest(job_id: ObjectIdStr, me: Student, jobs: Jobs) -> Response:
    await jobs.interest(me.id, job_id)
    return Response(status_code=204)
