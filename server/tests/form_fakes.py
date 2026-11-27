"""Small fillable PDF forms made in code, so form tests need no files from the internet."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import cast

from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    FloatObject,
    NameObject,
    NumberObject,
    TextStringObject,
)


@dataclass
class FakeField:
    name: str
    kind: str = "text"  # text, checkbox, radio, choice
    tooltip: str | None = None
    options: list[str] = field(default_factory=list)
    required: bool = False
    max_length: int | None = None


def _appearance(writer: PdfWriter) -> object:
    stream = DecodedStreamObject()
    stream.set_data(b"")
    stream.update(
        {
            NameObject("/Type"): NameObject("/XObject"),
            NameObject("/Subtype"): NameObject("/Form"),
            NameObject("/BBox"): ArrayObject(
                [FloatObject(0), FloatObject(0), FloatObject(12), FloatObject(12)]
            ),
        }
    )
    return writer._add_object(stream)


def make_form(fields: list[FakeField], pages: int = 1) -> bytes:
    """A blank form with these fields spread over `pages` pages (Helvetica, like most real forms)."""
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=595, height=842)
    font = writer._add_object(
        DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
    )
    all_fields = ArrayObject()
    for i, spec in enumerate(fields):
        page = writer.pages[i % pages]
        y = 780 - 30 * (i // pages)
        rect = ArrayObject([FloatObject(200), FloatObject(y), FloatObject(500), FloatObject(y + 20)])
        flags = 2 if spec.required else 0
        base = {
            NameObject("/T"): TextStringObject(spec.name),
            NameObject("/DA"): TextStringObject("/Helv 10 Tf 0 g"),
        }
        if spec.tooltip:
            base[NameObject("/TU")] = TextStringObject(spec.tooltip)
        if spec.kind in ("text", "choice"):
            widget = DictionaryObject(
                base
                | {
                    NameObject("/Type"): NameObject("/Annot"),
                    NameObject("/Subtype"): NameObject("/Widget"),
                    NameObject("/FT"): NameObject("/Tx" if spec.kind == "text" else "/Ch"),
                    NameObject("/Rect"): rect,
                    NameObject("/Ff"): NumberObject(flags | (1 << 17 if spec.kind == "choice" else 0)),
                    NameObject("/P"): page.indirect_reference,
                }
            )
            if spec.max_length:
                widget[NameObject("/MaxLen")] = NumberObject(spec.max_length)
            if spec.kind == "choice":
                widget[NameObject("/Opt")] = ArrayObject([TextStringObject(o) for o in spec.options])
            ref = writer._add_object(widget)
            page.setdefault(NameObject("/Annots"), ArrayObject()).append(ref)
            all_fields.append(ref)
        elif spec.kind == "checkbox":
            on = spec.options[0] if spec.options else "Yes"
            widget = DictionaryObject(
                base
                | {
                    NameObject("/Type"): NameObject("/Annot"),
                    NameObject("/Subtype"): NameObject("/Widget"),
                    NameObject("/FT"): NameObject("/Btn"),
                    NameObject("/Rect"): rect,
                    NameObject("/Ff"): NumberObject(flags),
                    NameObject("/V"): NameObject("/Off"),
                    NameObject("/AS"): NameObject("/Off"),
                    NameObject("/AP"): DictionaryObject(
                        {
                            NameObject("/N"): DictionaryObject(
                                {
                                    NameObject("/" + on): _appearance(writer),
                                    NameObject("/Off"): _appearance(writer),
                                }
                            )
                        }
                    ),
                    NameObject("/P"): page.indirect_reference,
                }
            )
            ref = writer._add_object(widget)
            page.setdefault(NameObject("/Annots"), ArrayObject()).append(ref)
            all_fields.append(ref)
        else:  # radio: a parent field with one widget per option
            parent = DictionaryObject(
                base
                | {
                    NameObject("/FT"): NameObject("/Btn"),
                    NameObject("/Ff"): NumberObject(flags | (1 << 15) | (1 << 14)),
                    NameObject("/V"): NameObject("/Off"),
                    NameObject("/Kids"): ArrayObject(),
                }
            )
            parent_ref = writer._add_object(parent)
            for j, option in enumerate(spec.options):
                kid_rect = ArrayObject(
                    [
                        FloatObject(200 + 80 * j),
                        FloatObject(y),
                        FloatObject(212 + 80 * j),
                        FloatObject(y + 12),
                    ]
                )
                kid = DictionaryObject(
                    {
                        NameObject("/Type"): NameObject("/Annot"),
                        NameObject("/Subtype"): NameObject("/Widget"),
                        NameObject("/Parent"): parent_ref,
                        NameObject("/Rect"): kid_rect,
                        NameObject("/AS"): NameObject("/Off"),
                        NameObject("/AP"): DictionaryObject(
                            {
                                NameObject("/N"): DictionaryObject(
                                    {
                                        NameObject("/" + option): _appearance(writer),
                                        NameObject("/Off"): _appearance(writer),
                                    }
                                )
                            }
                        ),
                        NameObject("/P"): page.indirect_reference,
                    }
                )
                kid_ref = writer._add_object(kid)
                cast(ArrayObject, parent["/Kids"]).append(kid_ref)
                page.setdefault(NameObject("/Annots"), ArrayObject()).append(kid_ref)
            all_fields.append(parent_ref)
    writer._root_object[NameObject("/AcroForm")] = writer._add_object(
        DictionaryObject(
            {
                NameObject("/Fields"): all_fields,
                NameObject("/DA"): TextStringObject("/Helv 10 Tf 0 g"),
                NameObject("/DR"): DictionaryObject(
                    {NameObject("/Font"): DictionaryObject({NameObject("/Helv"): font})}
                ),
            }
        )
    )
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


SCHOLARSHIP_FORM = [
    FakeField("applicant_name", tooltip="Name of the applicant (as on marksheet)", required=True),
    FakeField("fatherName", tooltip=None, required=True),
    FakeField("dob", tooltip="Date of birth (DD/MM/YYYY)", required=True, max_length=10),
    FakeField("gender", kind="radio", tooltip="Gender", options=["Male", "Female", "Other"]),
    FakeField("category", kind="choice", tooltip="Category", options=["General", "SC", "ST", "OBC", "EWS"]),
    FakeField("mobile", tooltip="Mobile number", max_length=10),
    FakeField("aadhaar", tooltip="Aadhaar number", max_length=12),
    FakeField("college", tooltip="Name of the institution"),
    FakeField("income", tooltip="Annual family income (Rs.)"),
    FakeField("district", tooltip="District"),
    FakeField("declaration", kind="checkbox", tooltip="I declare that the above is true", options=["Yes"]),
    FakeField("date", tooltip="Date"),
    FakeField("office_use", tooltip="For office use only"),
]


def scholarship_form() -> bytes:
    return make_form(SCHOLARSHIP_FORM, pages=2)


def flat_pdf() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
