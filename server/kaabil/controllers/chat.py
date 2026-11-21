from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile

from kaabil.controllers.deps import Chat, Student
from kaabil.core.http import ERRORS, ApiError, roles
from kaabil.dto.chat import ChatTurnForm, ChatTurnOut
from kaabil.shared.common import ClientId, Lang, ObjectIdStr, Slug, Workflow

router = APIRouter(tags=["chat"], responses=ERRORS)
MAX_AUDIO_BYTES = 4 * 1024 * 1024


async def turn_form(
    request: Request,
    message_id: Annotated[ClientId, Form()],
    lang: Annotated[Lang, Form()],
    thread_id: Annotated[ObjectIdStr | None, Form()] = None,
    action: Annotated[Literal["start", "answer", "agree", "change"], Form()] = "answer",
    button: Annotated[Workflow | None, Form()] = None,
    text: Annotated[str | None, Form(max_length=2000)] = None,
    choice: Annotated[Slug | None, Form()] = None,
) -> ChatTurnForm:
    allowed = {"message_id", "lang", "thread_id", "action", "button", "text", "choice", "audio"}
    if set(await request.form()) - allowed:
        raise ApiError(422, "invalid_message", "Unknown chat form field")
    return ChatTurnForm(
        message_id=message_id,
        lang=lang,
        thread_id=thread_id,
        action=action,
        button=button,
        text=text,
        choice=choice,
    )


@router.post("/chat/turn", response_model=ChatTurnOut, openapi_extra=roles("student"))
async def chat_turn(
    request: Request,
    me: Student,
    chat: Chat,
    form: Annotated[ChatTurnForm, Depends(turn_form)],
    audio: Annotated[UploadFile | None, File(description="Spoken answer (wav, m4a, ogg)")] = None,
) -> ChatTurnOut:
    """One student message in, one reply out (Know me, Plan my path, Find money).

    The reply comes back in this response. A repeated `message_id` returns the stored reply.
    """
    clip = None
    if audio is not None:
        clip = await audio.read(MAX_AUDIO_BYTES + 1)
        if len(clip) > MAX_AUDIO_BYTES:
            raise ApiError(413, "audio_too_large", "Audio clips must be at most 4 MB")
    result = await chat.turn(me, form, clip, audio.filename or "answer.wav" if audio else "answer.wav")
    if result.audio_token is not None:
        return result.response.model_copy(
            update={"reply_audio_url": str(request.url_for("chat_audio", token=result.audio_token))}
        )
    return result.response


@router.get(
    "/chat/audio/{token}",
    response_class=Response,
    name="chat_audio",
    openapi_extra=roles("public"),
    responses={200: {"content": {"audio/wav": {"schema": {"type": "string", "format": "binary"}}}}},
)
async def chat_audio(token: str, chat: Chat) -> Response:
    """Play one reply using its signed, five-minute capability link."""
    return Response(
        await chat.audio(token), media_type="audio/wav", headers={"Cache-Control": "private, no-store"}
    )
