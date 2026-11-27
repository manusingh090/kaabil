"""Reading and filling fillable PDF forms (AcroForm) with pypdf.

`read_fields` lists a blank form's fields; `fill` writes values into a copy; `compose` adds the
student's documents and a checklist as pages after the form. Uploaded PDFs are untrusted: size and page
limits, no encrypted files, and scripts and auto-run actions are removed from what we hand back.
English forms only for now: pypdf draws field text with the form's own font and does no shaping, so
Hindi and Marathi values would come out broken.
"""

from __future__ import annotations

import io
import re
import textwrap
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, cast

from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError
from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError
from pypdf.generic import DictionaryObject, NameObject

from kaabil.shared.forms import FieldType, FormFieldInfo

MAX_PAGES = 40
MAX_FIELDS = 400
MAX_DOCUMENT_PAGES = 20
"""Pages taken from one attached PDF document."""

_FF_REQUIRED = 1 << 1
_FF_RADIO = 1 << 15
_FF_PUSHBUTTON = 1 << 16

A4_150DPI = (1240, 1754)


class PdfFormError(Exception):
    """A PDF we cannot use as a form. `code` is the API error code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Attachment:
    title: str
    content_type: str
    data: bytes


def _open(data: bytes) -> PdfReader:
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted and not reader.decrypt(""):
            raise PdfFormError("pdf_encrypted", "This PDF is locked with a password")
        pages = len(reader.pages)
    except PdfFormError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, AttributeError) as ex:
        raise PdfFormError("pdf_unreadable", "This file could not be read as a PDF") from ex
    if pages > MAX_PAGES:
        raise PdfFormError("pdf_too_long", f"Forms can have at most {MAX_PAGES} pages")
    return reader


def _full_name(annot: Any) -> str:
    parts: list[str] = []
    node = annot
    seen = 0
    while node is not None and seen < 20:
        title = node.get("/T")
        if title is not None:
            parts.append(str(title))
        parent = node.get("/Parent")
        node = parent.get_object() if parent is not None else None
        seen += 1
    return ".".join(reversed(parts))


def _inherited(annot: Any, key: str) -> Any:
    node = annot
    for _ in range(20):
        if node is None:
            return None
        if key in node:
            return node[key]
        parent = node.get("/Parent")
        node = parent.get_object() if parent is not None else None
    return None


def _label(annot: Any, name: str) -> str:
    tooltip = _inherited(annot, "/TU")
    if tooltip:
        text = " ".join(str(tooltip).split())
        if text:
            return text[:300]
    last = name.rsplit(".", 1)[-1]
    last = re.sub(r"\[\d+\]$", "", last)
    words = re.sub(r"([a-z])([A-Z])", r"\1 \2", last).replace("_", " ").replace("-", " ")
    return " ".join(words.split())[:300] or last[:300]


def _states(annot: Any) -> list[str]:
    ap = annot.get("/AP")
    normal = ap.get_object().get("/N") if ap is not None else None
    if normal is None:
        return []
    normal = normal.get_object()
    if not isinstance(normal, DictionaryObject):
        return []
    return [str(k).lstrip("/") for k in normal if str(k) != "/Off"]


def read_fields(data: bytes) -> list[FormFieldInfo]:
    """Every fillable field in page order. A PDF with no fields (flat or scanned) is refused."""
    reader = _open(data)
    root = cast(DictionaryObject, reader.trailer["/Root"].get_object())
    if "/AcroForm" not in root:
        raise PdfFormError(
            "form_not_fillable",
            "This PDF has no boxes to fill. Only fillable PDF forms work for now, not scans or photos.",
        )
    fields: dict[str, FormFieldInfo] = {}
    try:
        for page_no, page in enumerate(reader.pages, start=1):
            for ref in page.get("/Annots") or []:
                annot = ref.get_object()
                if annot.get("/Subtype") != "/Widget":
                    continue
                name = _full_name(annot)
                ft = _inherited(annot, "/FT")
                if not name or ft is None:
                    continue
                flags = int(_inherited(annot, "/Ff") or 0)
                kind: FieldType
                if ft == "/Tx":
                    kind = "text"
                elif ft == "/Ch":
                    kind = "choice"
                elif ft == "/Btn":
                    if flags & _FF_PUSHBUTTON:
                        continue
                    kind = "radio" if flags & _FF_RADIO else "checkbox"
                else:
                    continue  # signatures and anything else are left for the student
                if name in fields:
                    known = fields[name]
                    if kind in ("radio", "checkbox"):
                        extra = [s for s in _states(annot) if s not in known.options]
                        known.options.extend(extra[: 60 - len(known.options)])
                    continue
                options: list[str] = []
                if kind in ("radio", "checkbox"):
                    options = _states(annot)
                elif kind == "choice":
                    for opt in _inherited(annot, "/Opt") or []:
                        value = opt.get_object()
                        options.append(str(value[0] if isinstance(value, list) else value))
                max_len = _inherited(annot, "/MaxLen")
                fields[name] = FormFieldInfo(
                    name=name[:300],
                    label=_label(annot, name),
                    type=kind,
                    options=[o[:120] for o in options[:60]],
                    max_length=int(max_len) if max_len else None,
                    page=page_no,
                    required=bool(flags & _FF_REQUIRED),
                )
                if len(fields) > MAX_FIELDS:
                    raise PdfFormError("form_too_big", f"Forms can have at most {MAX_FIELDS} boxes")
    except PdfFormError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, AttributeError) as ex:
        raise PdfFormError("pdf_unreadable", "The boxes in this PDF could not be read") from ex
    if not fields:
        raise PdfFormError(
            "form_not_fillable",
            "This PDF has no boxes to fill. Only fillable PDF forms work for now, not scans or photos.",
        )
    return list(fields.values())


def _strip_active_content(writer: PdfWriter) -> None:
    """No scripts or auto-run actions in what we give back, and no XFA (we fill the AcroForm)."""
    root = writer._root_object
    for key in ("/OpenAction", "/AA"):
        if key in root:
            del root[key]
    names = root.get("/Names")
    if names is not None:
        names = names.get_object()
        for key in ("/JavaScript", "/EmbeddedFiles"):
            if key in names:
                del names[key]
    form = root.get("/AcroForm")
    if form is not None and "/XFA" in form.get_object():
        del form.get_object()["/XFA"]
    for page in writer.pages:
        if "/AA" in page:
            del page["/AA"]
        for ref in page.get("/Annots") or []:
            annot = ref.get_object()
            for key in ("/A", "/AA"):
                if key in annot and annot.get("/Subtype") == "/Widget":
                    del annot[key]


def fill(data: bytes, values: Mapping[str, str | bool], fields: Sequence[FormFieldInfo]) -> bytes:
    """A copy of the form with `values` written in. Text and list values are strings; a checkbox is
    ticked with True; a radio group takes the option's name."""
    reader = _open(data)
    writer = PdfWriter(clone_from=reader)
    _strip_active_content(writer)
    by_name = {f.name: f for f in fields}
    text_values: dict[str, Any] = {}
    for name, value in values.items():
        field = by_name.get(name)
        if field is None:
            continue
        if field.type == "checkbox":
            if value is True:
                on = field.options[0] if field.options else "Yes"
                text_values[name] = NameObject("/" + on)
            elif value is False:
                text_values[name] = NameObject("/Off")
        elif field.type == "radio":
            if isinstance(value, str) and value in field.options:
                text_values[name] = NameObject("/" + value)
        elif isinstance(value, str):
            text = value if field.max_length is None else value[: field.max_length]
            text_values[name] = text
    try:
        writer.update_page_form_field_values(None, text_values, auto_regenerate=False)
    except (PdfReadError, ValueError, KeyError, TypeError, AttributeError) as ex:
        raise PdfFormError("pdf_fill_failed", "This form could not be filled") from ex
    writer.set_need_appearances_writer(True)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _image_pdf(data: bytes) -> bytes:
    try:
        image = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as ex:
        raise PdfFormError("document_unreadable", "A document image could not be read") from ex
    image = image.convert("RGB")
    image.thumbnail((1800, 1800))
    out = io.BytesIO()
    image.save(out, "PDF", resolution=150)
    return out.getvalue()


def checklist_page(title: str, lines: Iterable[str]) -> bytes:
    """One A4 page listing what is in the file and what is left to do, as a PDF."""
    page = Image.new("RGB", A4_150DPI, "white")
    draw = ImageDraw.Draw(page)
    heading = ImageFont.load_default(size=44)
    body = ImageFont.load_default(size=28)
    y = 110
    draw.text((100, y), title[:60], fill="black", font=heading)
    y += 90
    for line in lines:
        for i, part in enumerate(textwrap.wrap(line, 70) or [""]):
            draw.text((100 if i == 0 else 140, y), part, fill="black", font=body)
            y += 42
            if y > A4_150DPI[1] - 100:
                break
        y += 10
    out = io.BytesIO()
    page.save(out, "PDF", resolution=150)
    return out.getvalue()


def compose(filled: bytes, attachments: Sequence[Attachment], checklist: bytes | None = None) -> bytes:
    """The filled form, then each document as pages (images become a page each), then the checklist."""
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(filled)))
    for item in attachments:
        part = _image_pdf(item.data) if item.content_type.startswith("image/") else item.data
        try:
            reader = _open(part)
            for page in reader.pages[:MAX_DOCUMENT_PAGES]:
                added = writer.add_page(page)
                if "/Annots" in added:
                    del added["/Annots"]  # a document's own form boxes or links are not carried over
        except PdfFormError as ex:
            raise PdfFormError(
                "document_unreadable", f"{item.title} could not be added: {ex.message}"
            ) from ex
    if checklist is not None:
        writer.add_page(PdfReader(io.BytesIO(checklist)).pages[0])
    _strip_active_content(writer)
    writer.set_need_appearances_writer(True)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def filled_values(data: bytes) -> dict[str, str]:
    """What a filled PDF holds in each field (for tests and the preview check)."""
    reader = _open(data)
    out: dict[str, str] = {}
    for name, field in (reader.get_fields() or {}).items():
        value = field.get("/V")
        if value is not None:
            out[name] = str(value)
    return out
