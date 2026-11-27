"""Fill any form: the student's documents, form details and forms (English fillable PDFs for now)."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Path, Request, Response, UploadFile

from kaabil.controllers.deps import Forms, Student
from kaabil.core.http import ERRORS, ApiError, roles
from kaabil.dto.forms import (
    DetailsIn,
    DetailsOut,
    DocumentOut,
    DownloadLink,
    FormEdit,
    FormOut,
    FormSummary,
    HeardOut,
)
from kaabil.services.form_service import LINK_SECONDS
from kaabil.shared.files import FILE_RULES, normalise_content_type, sniff
from kaabil.shared.forms import DocumentType

router = APIRouter(tags=["fill any form"], responses=ERRORS)

ObjectId = Annotated[str, Path(pattern=r"^[0-9a-f]{24}$")]
MAX_AUDIO = FILE_RULES["voice_note"].max_bytes


async def _read(upload: UploadFile, limit: int, what: str) -> bytes:
    data = await upload.read(limit + 1)
    if len(data) > limit:
        raise ApiError(413, "file_too_large", f"{what} must be at most {limit // (1024 * 1024)} MB")
    if not data:
        raise ApiError(422, "empty_file", f"{what} is empty")
    return data


def _type(upload: UploadFile, data: bytes) -> str:
    """The declared type; a generic one (what many clients send) is replaced by what the first bytes
    show. The file service still checks the type is allowed for this kind of file."""
    declared = normalise_content_type(upload.content_type or "")
    if declared in ("", "application/octet-stream"):
        return sniff(data) or declared or "application/octet-stream"
    return declared


def _download(name: str, content_type: str, data: bytes, inline: bool) -> Response:
    disposition = "inline" if inline else "attachment"
    return Response(
        content=data,
        media_type=content_type,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


# ---------------------------------------------------------------- details


@router.get("/me/form-details", response_model=DetailsOut, openapi_extra=roles("student"))
async def get_details(me: Student, forms: Forms) -> DetailsOut:
    """Details the student typed for earlier forms (name, parents, address, bank...), reused on the next."""
    return await forms.details(me.id)


@router.patch("/me/form-details", response_model=DetailsOut, openapi_extra=roles("student"))
async def save_details(body: DetailsIn, me: Student, forms: Forms) -> DetailsOut:
    """Change saved details; an empty string removes one. 422 `invalid_answer` says what is wrong."""
    return await forms.save_details(me.id, body.values)


# ---------------------------------------------------------------- documents


@router.post("/documents", response_model=DocumentOut, status_code=201, openapi_extra=roles("student"))
async def add_document(
    me: Student,
    forms: Forms,
    file: Annotated[UploadFile, File(description="PDF, JPEG or PNG, at most 5 MB")],
    type: Annotated[DocumentType, Form(description="What the document is")],
    title: Annotated[str, Form(min_length=1, max_length=120, description="A name the student knows it by")],
) -> DocumentOut:
    """Upload a document once (marksheet, income certificate, photo...) to attach to any form. Stored
    encrypted; only the student can read it."""
    data = await _read(file, FILE_RULES["document"].max_bytes, "A document")
    return await forms.add_document(me.id, type, title, file.filename or title, _type(file, data), data)


@router.get("/documents", response_model=list[DocumentOut], openapi_extra=roles("student"))
async def list_documents(me: Student, forms: Forms) -> list[DocumentOut]:
    return await forms.documents(me.id)


@router.get(
    "/documents/{document_id}/file",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}, "image/jpeg": {}, "image/png": {}}}},
    openapi_extra=roles("student"),
)
async def document_file(document_id: ObjectId, me: Student, forms: Forms) -> Response:
    """The document itself, only for its owner."""
    content_type, data = await forms.document_file(me.id, document_id)
    return _download("document", content_type, data, inline=True)


@router.delete("/documents/{document_id}", status_code=204, openapi_extra=roles("student"))
async def delete_document(document_id: ObjectId, me: Student, forms: Forms) -> Response:
    """Delete the document; it is also taken off any form it was attached to."""
    await forms.delete_document(me.id, document_id)
    return Response(status_code=204)


# ---------------------------------------------------------------- forms


@router.post("/forms", response_model=FormOut, status_code=201, openapi_extra=roles("student"))
async def upload_form(
    me: Student,
    forms: Forms,
    file: Annotated[UploadFile, File(description="A blank fillable PDF form in English, at most 5 MB")],
) -> FormOut:
    """Upload a blank form. Its boxes are read and matched to the student's details (the AI sees only the
    box labels, never the student's data). 422 `form_not_fillable` for a scan, photo or flat PDF."""
    data = await _read(file, FILE_RULES["form"].max_bytes, "The form")
    return await forms.upload(me.id, file.filename or "form.pdf", _type(file, data), data)


@router.get("/forms", response_model=list[FormSummary], openapi_extra=roles("student"))
async def list_forms(me: Student, forms: Forms) -> list[FormSummary]:
    return await forms.all_forms(me.id)


@router.get("/forms/{form_id}", response_model=FormOut, openapi_extra=roles("student"))
async def get_form(form_id: ObjectId, me: Student, forms: Forms) -> FormOut:
    """Every box with what will be written and where it comes from, and the questions still to answer
    (`missing`, in form order: ask one at a time)."""
    return await forms.get(me.id, form_id)


@router.patch("/forms/{form_id}", response_model=FormOut, openapi_extra=roles("student"))
async def edit_form(form_id: ObjectId, body: FormEdit, me: Student, forms: Forms) -> FormOut:
    """Answer questions (saved for the next forms too), change single boxes in the preview, or choose
    the documents to attach. A change after the PDF was made means making it again."""
    return await forms.edit(me.id, form_id, body)


@router.post("/forms/{form_id}/fill", response_model=FormOut, openapi_extra=roles("student"))
async def fill_form(form_id: ObjectId, me: Student, forms: Forms) -> FormOut:
    """Make the PDF: the filled form, the chosen documents as pages, and a checklist page. Boxes still
    without an answer stay blank and are listed on the checklist."""
    return await forms.make_pdf(me.id, form_id)


@router.get(
    "/forms/{form_id}/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}, "description": "The filled form"}},
    openapi_extra=roles("student"),
)
async def form_pdf(form_id: ObjectId, me: Student, forms: Forms) -> Response:
    """The filled PDF, only for its owner. 409 `not_filled_yet` before /fill."""
    name, data = await forms.pdf(me.id, form_id)
    return _download(name, "application/pdf", data, inline=False)


@router.post("/forms/{form_id}/link", response_model=DownloadLink, openapi_extra=roles("student"))
async def form_link(form_id: ObjectId, request: Request, me: Student, forms: Forms) -> DownloadLink:
    """A signed five-minute link to the filled PDF, for opening it in a browser tab or sharing it on
    the phone. It stops working when the form is filled again."""
    token = await forms.download_token(me.id, form_id)
    return DownloadLink(url=str(request.url_for("form_download", token=token)), expires_in=LINK_SECONDS)


@router.get(
    "/forms/download/{token}",
    response_class=Response,
    name="form_download",
    responses={200: {"content": {"application/pdf": {}}, "description": "The filled form"}},
    openapi_extra=roles("public"),
)
async def form_download(token: str, forms: Forms) -> Response:
    """The filled PDF through its signed link (404 `link_expired` once it is old or replaced)."""
    name, data = await forms.pdf_by_token(token)
    return _download(name, "application/pdf", data, inline=True)


@router.delete("/forms/{form_id}", status_code=204, openapi_extra=roles("student"))
async def delete_form(form_id: ObjectId, me: Student, forms: Forms) -> Response:
    """Delete the form, its filled copy and their files. Saved details and documents stay."""
    await forms.delete(me.id, form_id)
    return Response(status_code=204)


@router.post("/forms/hear", response_model=HeardOut, openapi_extra=roles("student"))
async def hear_answer(
    me: Student,
    forms: Forms,
    audio: Annotated[UploadFile, File(description="A spoken answer in English, at most 30 seconds")],
) -> HeardOut:
    """Turn a spoken answer into text for the student to check before sending it as an answer."""
    data = await _read(audio, MAX_AUDIO, "The recording")
    return await forms.hear(data, audio.filename or "answer.wav")
