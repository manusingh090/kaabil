"""Fill any form: the student's reusable form details, their documents, and each uploaded form."""

from __future__ import annotations

from typing import ClassVar, Literal

from pydantic import Field

from kaabil.models.base import Index, UserDoc
from kaabil.shared.common import ObjectIdStr
from kaabil.shared.forms import BoxValue, DetailKey, DocumentType, FieldMatch, FormFieldInfo


class FormDetails(UserDoc):
    """Details the student typed for a form, kept to fill the next one. Profile facts are not copied
    here; they are read when a form is filled. Deleted with the profile. Demo scope: Aadhaar and bank
    numbers are stored like any other detail (decided 2026-11-28)."""

    collection: ClassVar[str] = "form_details"
    indexes: ClassVar[tuple[Index, ...]] = (Index(name="student", keys=(("student_id", 1),), unique=True),)

    student_id: ObjectIdStr
    values: dict[DetailKey, str] = Field(default_factory=dict)


class StudentDocument(UserDoc):
    """A document the student uploaded once to attach to forms (the bytes are an encrypted stored file)."""

    collection: ClassVar[str] = "documents"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="student_created", keys=(("student_id", 1), ("created_at", -1))),
    )

    student_id: ObjectIdStr
    file_id: ObjectIdStr
    type: DocumentType
    title: str = Field(min_length=1, max_length=120)
    content_type: str = Field(max_length=100)
    size: int = Field(gt=0)


FormStatus = Literal["needs_answers", "ready", "filled"]


class FormDoc(UserDoc):
    """One uploaded form: its fields as read, how each was matched, what the student changed, and the
    filled file once made."""

    collection: ClassVar[str] = "forms"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="student_created", keys=(("student_id", 1), ("created_at", -1))),
    )

    student_id: ObjectIdStr
    title: str = Field(min_length=1, max_length=200)
    blank_file_id: ObjectIdStr
    fields: list[FormFieldInfo] = Field(default_factory=list, max_length=400)
    matches: list[FieldMatch] = Field(default_factory=list, max_length=400)
    matched_by: Literal["ai", "keywords"]
    overrides: list[BoxValue] = Field(
        default_factory=list, max_length=400, description="Boxes the student changed in the preview"
    )
    document_ids: list[ObjectIdStr] = Field(default_factory=list, max_length=20)
    status: FormStatus = "needs_answers"
    filled_file_id: ObjectIdStr | None = None

    def override_map(self) -> dict[str, str | bool]:
        return {box.field: box.value for box in self.overrides}
