from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile

from kaabil.routes.common import AUTH, ERRORS, not_built, roles
from kaabil.schemas.api.chat import ChatTurnForm, ChatTurnOut

router = APIRouter(tags=["chat"], responses=ERRORS)


@router.post("/chat/turn", response_model=ChatTurnOut, dependencies=AUTH, openapi_extra=roles("student"))
def chat_turn(
    form: Annotated[ChatTurnForm, Form()],
    audio: Annotated[UploadFile | None, File(description="Spoken answer (wav, m4a, ogg)")] = None,
) -> ChatTurnOut:
    """One student message in, one reply out (Know me, Plan my path, Find money).

    The reply comes back in this response. A repeated `message_id` returns the stored reply.
    """
    not_built()
