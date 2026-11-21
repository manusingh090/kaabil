"""One student message in, one reply out (docs/PROFILE_FLOW.md section 3).

The answer travels as multipart form data: the fields below plus an optional `audio` file.
The reply comes back in the response to that same request; nothing is pushed.
Sending the same `message_id` again returns the stored reply (the offline queue may retry).
"""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from kaabil.shared.common import ClientId, Lang, Model, ObjectIdStr, Slug, Workflow
from kaabil.shared.domain import CareerCard, Choice, KaabilCard, SchemeResult, Stage


class ChatTurnForm(Model):
    """Form fields of POST /chat/turn. Send `text`, or attach `audio`, or neither for `start`."""

    message_id: ClientId
    thread_id: ObjectIdStr | None = Field(None, description="None starts a new conversation")
    lang: Lang
    action: Literal["start", "answer", "agree", "change"] = "answer"
    button: Workflow | None = Field(None, description="Know me / Plan my path / Find money tapped")
    text: str | None = Field(None, max_length=2000, description="Typed answer, in the student's language")
    choice: Slug | None = Field(
        None, description="The `id` of a tapped choice from the last reply's `choices`"
    )


class Progress(Model):
    asked: int = Field(ge=0)
    max: int = Field(ge=1)


class ProfileCardOut(Model):
    kind: Literal["profile"] = "profile"
    card: KaabilCard


class CareerCardOut(Model):
    """One suggested path (stage career_results). `GET /careers/{career_id}` has the full path."""

    kind: Literal["career"] = "career"
    card: CareerCard


class SchemeCardOut(Model):
    """One scholarship checked (stage eligibility_results): status, every criterion with its clause,
    documents, amounts, deadline and the official apply link. `GET /schemes/{scheme_id}` has the scheme."""

    kind: Literal["scheme"] = "scheme"
    result: SchemeResult


TurnCard = Annotated[ProfileCardOut | CareerCardOut | SchemeCardOut, Field(discriminator="kind")]


class ChatTurnOut(Model):
    message_id: ClientId
    thread_id: ObjectIdStr
    workflow: Workflow | None
    stage: Stage
    reply_text: str = Field(description="In the student's language")
    reply_audio_url: str | None = Field(None, description="Spoken reply; short-lived signed link")
    readback: str | None = Field(None, description="Stage readback: the summary to agree with")
    progress: Progress | None = Field(None, description="Profile interview only")
    buttons: list[Workflow] = Field(default_factory=list, description="Stage choose: show these buttons")
    choices: list[Choice] = Field(
        default_factory=list, description="Tap answers for this question; send one back as `choice`"
    )
    cards: list[TurnCard] = Field(
        default_factory=list,
        description="Each card has a `kind`: `profile` (the Kaabil Card), `career` (one suggested path) "
        "or `scheme` (one scholarship checked)",
    )
    replayed: bool = Field(False, description="True when this message_id was already answered")

    @model_validator(mode="after")
    def _readback_has_summary(self) -> Self:
        if self.stage in {"readback", "career_readback", "eligibility_readback"} and not self.readback:
            raise ValueError("stage readback needs the readback summary")
        return self
