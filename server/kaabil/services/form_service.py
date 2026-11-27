"""Fill any form (English forms, for the demo).

1. The student uploads a blank fillable PDF; code reads its boxes (`integrations/pdf_forms.py`).
2. A model sees only the box labels and matches each box to a detail (`agents/form_mapper.py`).
3. Values come from code: the profile's facts and name, details typed for earlier forms, and what
   the student answers now (one question per missing detail). Nothing the model says is written.
4. The student checks a preview, can change any box, picks documents, and gets one PDF: the filled
   form, the documents as pages, and a checklist.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt

from kaabil.core.config import Settings
from kaabil.core.http import ApiError
from kaabil.dto.forms import (
    DetailsOut,
    DocumentOut,
    FieldOut,
    FormEdit,
    FormOut,
    FormSummary,
    HeardOut,
    QuestionOut,
    ValueSource,
)
from kaabil.integrations.agents.form_mapper import match_fields
from kaabil.integrations.openrouter import AgentApi
from kaabil.integrations.pdf_forms import Attachment, PdfFormError, checklist_page, compose, fill, read_fields
from kaabil.models import FormDoc, StudentDocument
from kaabil.models.forms import FormStatus
from kaabil.repositories.form_repository import FormRepository
from kaabil.repositories.mongo import Db, new_id
from kaabil.repositories.profile_repository import ProfileRepository
from kaabil.repositories.user_repository import UserRepository
from kaabil.services.file_service import FileService, make_file_service
from kaabil.services.voice_service import AudioTooLong, VoiceService
from kaabil.shared.forms import DETAILS, BoxValue, DetailKey, DocumentType, FieldMatch, FormFieldInfo

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))
MAX_FORMS = 30
LINK_SECONDS = 300
"""How long a download link for a filled form works."""
MAX_DOCUMENTS = 20
FROM_PROFILE: tuple[DetailKey, ...] = (
    "age",
    "district",
    "state",
    "course_name",
    "year_of_study",
    "class_level",
    "last_exam_percent",
    "family_income_inr_year",
    "gender",
    "social_category",
)
"""Profile facts with the same name and meaning as a form detail."""

CHOICE_WORDS: dict[str, tuple[str, ...]] = {
    "female": ("female", "f", "girl", "woman"),
    "male": ("male", "m", "boy", "man"),
    "other": ("other", "others", "transgender", "third gender", "o"),
    "general": ("general", "gen", "open", "ur", "unreserved", "gn"),
    "sc": ("sc", "scheduled caste"),
    "st": ("st", "scheduled tribe"),
    "obc": ("obc", "other backward class", "other backward classes", "obc-ncl"),
    "ews": ("ews", "economically weaker section"),
}


def not_found(what: str = "Form") -> ApiError:
    return ApiError(404, "not_found", f"{what} not found")


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def pick_option(value: str, options: list[str]) -> str | None:
    """The option of a radio group or list that means `value` ("female" picks "F" or "Female")."""
    words = CHOICE_WORDS.get(value.lower(), (value.lower(),))
    for option in options:
        if _plain(option) in words or _plain(option) == _plain(value):
            return option
    return None


def check_answer(key: DetailKey, raw: str) -> str:
    """The answer in a standard form, or 422 with what is wrong."""
    spec = DETAILS[key]
    value = " ".join(raw.split())
    if not value:
        return ""

    def bad(message: str) -> ApiError:
        return ApiError(422, "invalid_answer", f"{spec.question} {message}")

    if spec.kind == "date":
        for pattern in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(value, pattern).date().strftime("%d/%m/%Y")
            except ValueError:
                continue
        raise bad("Write it as DD/MM/YYYY.")
    if spec.kind == "phone":
        digits = re.sub(r"\D", "", value)
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        if not re.fullmatch(r"[6-9]\d{9}", digits):
            raise bad("It needs 10 digits.")
        return digits
    if spec.kind == "email":
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}", value):
            raise bad("That does not look like an email address.")
        return value
    if spec.kind == "pin":
        digits = re.sub(r"\s", "", value)
        if not re.fullmatch(r"[1-9]\d{5}", digits):
            raise bad("A PIN code has 6 digits.")
        return digits
    if spec.kind == "number":
        digits = re.sub(r"[\s,]", "", value)
        if key == "aadhaar_number" and not re.fullmatch(r"\d{12}", digits):
            raise bad("An Aadhaar number has 12 digits.")
        if key == "bank_account_number" and not re.fullmatch(r"\d{9,18}", digits):
            raise bad("An account number has 9 to 18 digits.")
        if not re.fullmatch(r"\d+(\.\d+)?", digits):
            raise bad("Write it as a number.")
        return digits
    if spec.kind == "choice":
        for choice in spec.choices:
            if _plain(value) in CHOICE_WORDS.get(choice, (choice,)):
                return choice
        raise bad(f"Choose one of: {', '.join(spec.choices)}.")
    if key == "bank_ifsc":
        code = value.replace(" ", "").upper()
        if not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", code):
            raise bad("An IFSC code looks like SBIN0001234.")
        return code
    return value[:200]


class FormService:
    def __init__(
        self,
        forms: FormRepository,
        profiles: ProfileRepository,
        users: UserRepository,
        files: FileService,
        api: AgentApi | None,
        voice: VoiceService | None,
        link_secret: str = "",
    ) -> None:
        self._link_secret = link_secret
        self._forms = forms
        self._profiles = profiles
        self._users = users
        self._files = files
        self._api = api
        self._voice = voice

    # ------------------------------------------------------------ details

    async def details(self, student_id: str) -> DetailsOut:
        return DetailsOut(values=await self._forms.details(student_id))

    async def save_details(self, student_id: str, values: dict[DetailKey, str]) -> DetailsOut:
        clean = {key: check_answer(key, value) for key, value in values.items()}
        return DetailsOut(values=await self._forms.save_details(student_id, clean))

    async def _known(self, student_id: str) -> dict[DetailKey, tuple[str, ValueSource]]:
        """Every detail we can fill, with where it came from. Typed details win over profile facts."""
        known: dict[DetailKey, tuple[str, ValueSource]] = {}
        user = await self._users.get(student_id)
        if user is not None and user.name.strip():
            known["full_name"] = (" ".join(user.name.split()), "profile")
        profile = await self._profiles.get(student_id)
        if profile is not None:
            facts: dict[str, object] = {f.key: f.value for f in profile.facts}
            for key in FROM_PROFILE:
                value = facts.get(key)
                if value is None or isinstance(value, bool):
                    continue
                text = str(int(value)) if isinstance(value, float) and value.is_integer() else str(value)
                known[key] = (text, "profile")
        for key, value in (await self._forms.details(student_id)).items():
            known[key] = (value, "details")
        name = known.get("full_name")
        if name is not None:
            parts = name[0].split()
            known.setdefault("first_name", (parts[0], "worked_out"))
            if len(parts) > 1:
                known.setdefault("last_name", (parts[-1], "worked_out"))
        known["today"] = (datetime.now(IST).date().strftime("%d/%m/%Y"), "worked_out")
        if "place" not in known:
            place = known.get("village") or known.get("district")
            if place is not None:
                known["place"] = (place[0], "worked_out")
        return known

    # ------------------------------------------------------------ documents

    async def add_document(
        self, student_id: str, type_: DocumentType, title: str, filename: str, content_type: str, data: bytes
    ) -> DocumentOut:
        if len(await self._forms.documents(student_id)) >= MAX_DOCUMENTS:
            raise ApiError(
                409, "too_many_documents", f"Keep at most {MAX_DOCUMENTS} documents; delete one first"
            )
        stored = await self._files.save(student_id, "document", filename or title, content_type, data)
        doc = StudentDocument(
            id=new_id(),
            student_id=student_id,
            file_id=stored.id,
            type=type_,
            title=" ".join(title.split())[:120] or type_,
            content_type=stored.content_type,
            size=stored.size,
        )
        await self._forms.add_document(doc)
        return _document_out(doc)

    async def documents(self, student_id: str) -> list[DocumentOut]:
        return [_document_out(d) for d in await self._forms.documents(student_id)]

    async def document_file(self, student_id: str, document_id: str) -> tuple[str, bytes]:
        doc = await self._forms.document(student_id, document_id)
        if doc is None:
            raise not_found("Document")
        stored, data = await self._files.read(student_id, doc.file_id)
        return stored.content_type, data

    async def delete_document(self, student_id: str, document_id: str) -> None:
        doc = await self._forms.document(student_id, document_id)
        if doc is None:
            raise not_found("Document")
        await self._files.delete(student_id, doc.file_id)
        await self._forms.delete_document(student_id, document_id)

    # ------------------------------------------------------------ forms

    async def upload(self, student_id: str, filename: str, content_type: str, data: bytes) -> FormOut:
        if len(await self._forms.forms(student_id)) >= MAX_FORMS:
            raise ApiError(409, "too_many_forms", f"Keep at most {MAX_FORMS} forms; delete one first")
        self._files.check("form", content_type, data)
        try:
            fields = read_fields(data)
        except PdfFormError as ex:
            raise ApiError(422, ex.code, ex.message) from ex
        matches, matched_by = await match_fields(self._api, fields)
        stored = await self._files.save(student_id, "form", filename or "form.pdf", content_type, data)
        title = re.sub(r"\.pdf$", "", filename or "", flags=re.I).replace("_", " ").strip() or "Form"
        form = FormDoc(
            id=new_id(),
            student_id=student_id,
            title=title[:200],
            blank_file_id=stored.id,
            fields=fields,
            matches=matches,
            matched_by=matched_by,
        )
        known = await self._known(student_id)
        form.status = "needs_answers" if _missing(form, known) else "ready"
        await self._forms.add_form(form)
        return _form_out(form, known)

    async def all_forms(self, student_id: str) -> list[FormSummary]:
        """Each form with its status worked out now: answers saved on another form count here too."""
        known = await self._known(student_id)
        return [
            FormSummary(id=f.id, title=f.title, status=_status(f, known), created_at=f.created_at)
            for f in await self._forms.forms(student_id)
        ]

    async def get(self, student_id: str, form_id: str) -> FormOut:
        form = await self._form(student_id, form_id)
        return _form_out(form, await self._known(student_id))

    async def _form(self, student_id: str, form_id: str) -> FormDoc:
        form = await self._forms.form(student_id, form_id)
        if form is None:
            raise not_found()
        return form

    async def edit(self, student_id: str, form_id: str, body: FormEdit) -> FormOut:
        form = await self._form(student_id, form_id)
        if body.answers:
            clean = {key: check_answer(key, value) for key, value in body.answers.items()}
            await self._forms.save_details(student_id, clean)
        overrides = form.override_map()
        by_name = {f.name: f for f in form.fields}
        for name, value in body.fields.items():
            field = by_name.get(name)
            if field is None:
                raise ApiError(422, "unknown_field", f"This form has no box called {name}")
            if value is None:
                overrides.pop(name, None)
            elif field.type == "checkbox":
                if not isinstance(value, bool):
                    raise ApiError(422, "invalid_value", f"{field.label}: a tick box is true or false")
                overrides[name] = value
            elif isinstance(value, bool):
                raise ApiError(422, "invalid_value", f"{field.label}: needs text")
            elif field.type in ("radio", "choice") and field.options and value not in field.options:
                raise ApiError(
                    422, "invalid_value", f"{field.label}: choose one of {', '.join(field.options)}"
                )
            else:
                overrides[name] = value[: field.max_length or 500]
        boxes = [BoxValue(field=k, value=v) for k, v in overrides.items()]
        changes: dict[str, Any] = {"overrides": [b.model_dump() for b in boxes]}
        if body.document_ids is not None:
            owned = {d.id for d in await self._forms.documents(student_id)}
            if any(d not in owned for d in body.document_ids):
                raise not_found("Document")
            changes["document_ids"] = list(dict.fromkeys(body.document_ids))
        form = form.model_copy(update=changes | {"overrides": boxes})
        known = await self._known(student_id)
        changes["status"] = "needs_answers" if _missing(form, known) else "ready"
        updated = await self._forms.update_form(student_id, form_id, changes)
        if updated is None:
            raise not_found()
        return _form_out(updated, known)

    async def make_pdf(self, student_id: str, form_id: str) -> FormOut:
        """Fill the form with the current values and attach the chosen documents. Boxes still missing
        are left blank and listed on the checklist page, to be filled by hand."""
        form = await self._form(student_id, form_id)
        known = await self._known(student_id)
        _, blank = await self._files.read(student_id, form.blank_file_id)
        values = {f.name: v for f in _fields_out(form, known) if (v := f.value) is not None}
        attachments: list[Attachment] = []
        titles: list[str] = []
        for doc_id in form.document_ids:
            doc = await self._forms.document(student_id, doc_id)
            if doc is None:
                continue
            stored, data = await self._files.read(student_id, doc.file_id)
            attachments.append(Attachment(doc.title, stored.content_type, data))
            titles.append(doc.title)
        try:
            pdf = compose(
                fill(blank, values, form.fields),
                attachments,
                checklist_page("Checklist", _checklist(form, known, titles)),
            )
        except PdfFormError as ex:
            raise ApiError(422, ex.code, ex.message) from ex
        stored = await self._files.save(
            student_id, "filled_form", f"{form.title} filled.pdf", "application/pdf", pdf
        )
        old = form.filled_file_id
        updated = await self._forms.update_form(
            student_id, form_id, {"filled_file_id": stored.id, "status": "filled"}
        )
        if updated is None:
            await self._files.delete(student_id, stored.id)
            raise not_found()
        if old is not None:
            try:
                await self._files.delete(student_id, old)
            except ApiError:
                logger.warning("Old filled form %s was already gone", old)
        return _form_out(updated, known)

    async def pdf(self, student_id: str, form_id: str) -> tuple[str, bytes]:
        form = await self._form(student_id, form_id)
        if form.status != "filled" or form.filled_file_id is None:
            raise ApiError(409, "not_filled_yet", "Make the filled form first")
        _, data = await self._files.read(student_id, form.filled_file_id)
        return f"{form.title} filled.pdf", data

    async def download_token(self, student_id: str, form_id: str) -> str:
        """A five-minute link to this filled PDF, for a browser tab that cannot send the login token.
        It names the exact file, so a later fill makes it stop working."""
        form = await self._form(student_id, form_id)
        if form.status != "filled" or form.filled_file_id is None:
            raise ApiError(409, "not_filled_yet", "Make the filled form first")
        claims = {
            "purpose": "form_pdf",
            "student_id": student_id,
            "form_id": form_id,
            "file_id": form.filled_file_id,
            "exp": datetime.now(IST) + timedelta(seconds=LINK_SECONDS),
        }
        return jwt.encode(claims, self._link_secret, algorithm="HS256")

    async def pdf_by_token(self, token: str) -> tuple[str, bytes]:
        gone = ApiError(404, "link_expired", "This download link is invalid or expired")
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                self._link_secret,
                algorithms=["HS256"],
                options={"require": ["exp", "purpose", "student_id", "form_id", "file_id"]},
            )
        except jwt.PyJWTError as ex:
            raise gone from ex
        if claims["purpose"] != "form_pdf":
            raise gone
        form = await self._forms.form(claims["student_id"], claims["form_id"])
        if form is None or form.filled_file_id is None or form.filled_file_id != claims["file_id"]:
            raise gone
        _, data = await self._files.read(claims["student_id"], form.filled_file_id)
        return f"{form.title} filled.pdf", data

    async def delete(self, student_id: str, form_id: str) -> None:
        form = await self._form(student_id, form_id)
        for file_id in (form.blank_file_id, form.filled_file_id):
            if file_id is not None:
                try:
                    await self._files.delete(student_id, file_id)
                except ApiError:
                    logger.warning("Form file %s was already gone", file_id)
        await self._forms.delete_form(student_id, form_id)

    async def hear(self, audio: bytes, filename: str) -> HeardOut:
        if self._voice is None:
            raise ApiError(503, "voice_unavailable", "Voice is not set up; type the answer instead")
        try:
            heard = await self._voice.hear(audio, filename, "en")
        except AudioTooLong as ex:
            raise ApiError(413, "audio_too_long", str(ex)) from ex
        return HeardOut(text=heard.text)


# ---------------------------------------------------------------- building the answer


def _document_out(doc: StudentDocument) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        type=doc.type,
        title=doc.title,
        content_type=doc.content_type,
        size=doc.size,
        created_at=doc.created_at,
    )


def _value(
    field: FormFieldInfo, match: FieldMatch | None, known: dict[DetailKey, tuple[str, ValueSource]]
) -> tuple[str | bool | None, ValueSource | None]:
    if match is None or match.key not in known:
        return None, None
    value, source = known[match.key]
    if field.type == "checkbox":
        return (value.lower() == match.when) if match.when else None, source
    if field.type in ("radio", "choice") and field.options:
        option = pick_option(value, field.options)
        return (option, source) if option is not None else (None, None)
    if field.max_length is not None:
        value = value[: field.max_length]
    return value, source


def _fields_out(form: FormDoc, known: dict[DetailKey, tuple[str, ValueSource]]) -> list[FieldOut]:
    by_field = {m.field: m for m in form.matches}
    overrides = form.override_map()
    out = []
    for field in form.fields:
        match = by_field.get(field.name)
        value, source = _value(field, match, known)
        if field.name in overrides:
            value, source = overrides[field.name], "you"
        out.append(
            FieldOut(
                name=field.name,
                label=field.label,
                type=field.type,
                options=field.options,
                page=field.page,
                required=field.required,
                key=match.key if match else None,
                value=value,
                source=source,
            )
        )
    return out


def _missing(form: FormDoc, known: dict[DetailKey, tuple[str, ValueSource]]) -> list[QuestionOut]:
    """One question per detail that some box needs and we do not have, in form order. A first or last
    name box asks for the full name; a box the student already set in the preview asks nothing."""
    counts: dict[DetailKey, int] = {}
    overrides = form.override_map()
    for match in form.matches:
        if match.field in overrides:
            continue
        key: DetailKey = "full_name" if match.key in ("first_name", "last_name") else match.key
        if key in known or DETAILS[key].derived:
            continue
        counts[key] = counts.get(key, 0) + 1
    return [
        QuestionOut(
            key=key,
            question=DETAILS[key].question,
            kind=DETAILS[key].kind,
            choices=list(DETAILS[key].choices),
            fields=count,
        )
        for key, count in counts.items()
    ]


def _status(form: FormDoc, known: dict[DetailKey, tuple[str, ValueSource]]) -> FormStatus:
    if form.status == "filled":
        return "filled"
    return "needs_answers" if _missing(form, known) else "ready"


def _form_out(form: FormDoc, known: dict[DetailKey, tuple[str, ValueSource]]) -> FormOut:
    missing = _missing(form, known)
    status = _status(form, known)
    return FormOut(
        id=form.id,
        title=form.title,
        status=status,
        created_at=form.created_at,
        matched_by=form.matched_by,
        fields=_fields_out(form, known),
        missing=missing,
        document_ids=form.document_ids,
        has_pdf=form.status == "filled" and form.filled_file_id is not None,
    )


def _checklist(
    form: FormDoc, known: dict[DetailKey, tuple[str, ValueSource]], titles: list[str]
) -> list[str]:
    fields = _fields_out(form, known)
    lines = [f"Form: {form.title}. Filled by Kaabil on {datetime.now(IST).strftime('%d/%m/%Y')}."]
    lines.append("Read every box before you submit. Kaabil can make mistakes.")
    lines += [f"Attached: {t}" for t in titles] or ["No documents attached."]
    blank = [f.label for f in fields if f.value in (None, "") and f.type != "checkbox"]
    if blank:
        lines.append(f"Left blank ({len(blank)}), fill by hand if they apply: " + "; ".join(blank[:25]))
    ticks = [f.label for f in fields if f.type == "checkbox" and f.value is None]
    if ticks:
        lines.append("Tick boxes to check yourself: " + "; ".join(ticks[:15]))
    lines.append("Sign the form, and paste a photo if it asks for one.")
    return lines


def make_form_service(
    db: Db, settings: Settings, api: AgentApi | None = None, voice: VoiceService | None = None
) -> FormService:
    return FormService(
        FormRepository(db),
        ProfileRepository(db),
        UserRepository(db),
        make_file_service(db, settings),
        api,
        voice,
        settings.jwt_secret,
    )
