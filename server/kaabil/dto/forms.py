"""Fill any form: request and response bodies."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from kaabil.shared.common import Model, ObjectIdStr
from kaabil.shared.forms import DetailKey, DetailKind, DocumentType, FieldType

ValueSource = Literal["profile", "details", "you", "worked_out"]


class DetailsOut(Model):
    values: dict[DetailKey, str] = Field(description="Details typed for forms (profile facts are not here)")


class DetailsIn(Model):
    values: dict[DetailKey, str] = Field(
        max_length=40, description="Details to save for the next forms; an empty string removes one"
    )


class DocumentOut(Model):
    id: ObjectIdStr
    type: DocumentType
    title: str
    content_type: str
    size: int
    created_at: datetime


class FieldOut(Model):
    name: str
    label: str
    type: FieldType
    options: list[str]
    page: int
    required: bool
    key: DetailKey | None = Field(None, description="The detail this box was matched to; null = left for you")
    value: str | bool | None = Field(None, description="What will be written; a tick box is true or false")
    source: ValueSource | None = None


class QuestionOut(Model):
    key: DetailKey
    question: str
    kind: DetailKind
    choices: list[str]
    fields: int = Field(description="How many boxes this answer fills")


class FormSummary(Model):
    id: ObjectIdStr
    title: str
    status: Literal["needs_answers", "ready", "filled"]
    created_at: datetime


class FormOut(FormSummary):
    matched_by: Literal["ai", "keywords"]
    fields: list[FieldOut]
    missing: list[QuestionOut] = Field(description="Still to answer, in form order; ask one at a time")
    document_ids: list[ObjectIdStr]
    has_pdf: bool = Field(description="A filled PDF for the current answers is ready to download")


class FormEdit(Model):
    answers: dict[DetailKey, str] = Field(
        default_factory=dict,
        max_length=40,
        description="Answers to the questions; saved for the next forms too",
    )
    fields: dict[str, str | bool | None] = Field(
        default_factory=dict,
        max_length=400,
        description="Preview changes to single boxes (by field name); null puts a box back to Kaabil's value",
    )
    document_ids: list[ObjectIdStr] | None = Field(
        None,
        max_length=20,
        description="Documents to add after the form, in order; null leaves them as they are",
    )


class DownloadLink(Model):
    url: str = Field(description="Opens the filled PDF without a login token; works for 5 minutes")
    expires_in: int = Field(description="Seconds")


class HeardOut(Model):
    text: str = Field(description="What the student said, to check before it is sent as an answer")
