"""WhatsApp webhook (Meta WhatsApp Business Cloud API). Called by Meta, not the app, so no token:
the GET checks Meta's verify token and the POST checks Meta's signature. See server/WHATSAPP.md."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Header, Query, Request
from fastapi.responses import PlainTextResponse

from kaabil.controllers.deps import WhatsApp
from kaabil.core.http import ERRORS, ApiError, roles
from kaabil.dto.whatsapp import WebhookAck
from kaabil.services.whatsapp_service import MAX_WEBHOOK_BYTES

router = APIRouter(tags=["whatsapp"], responses=ERRORS)


@router.get(
    "/whatsapp/webhook",
    response_class=PlainTextResponse,
    responses={200: {"content": {"text/plain": {}}, "description": "The challenge, echoed"}},
    openapi_extra=roles("public"),
)
async def verify_webhook(
    whatsapp: WhatsApp,
    mode: Annotated[str | None, Query(alias="hub.mode")] = None,
    token: Annotated[str | None, Query(alias="hub.verify_token", max_length=256)] = None,
    challenge: Annotated[str | None, Query(alias="hub.challenge", max_length=256)] = None,
) -> PlainTextResponse:
    """Meta's subscription check: answers `hub.challenge` as plain text when `hub.mode` is
    `subscribe` and `hub.verify_token` matches WHATSAPP_VERIFY_TOKEN; 403 otherwise."""
    return PlainTextResponse(whatsapp.verify_handshake(mode, token, challenge))


@router.post(
    "/whatsapp/webhook",
    response_model=WebhookAck,
    openapi_extra={
        **roles("public"),
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": {"type": "object"}}},
            "description": "Meta's webhook body (messages and statuses), signed in X-Hub-Signature-256",
        },
    },
)
async def receive_webhook(
    request: Request,
    whatsapp: WhatsApp,
    background: BackgroundTasks,
    signature: Annotated[str | None, Header(alias="X-Hub-Signature-256")] = None,
) -> WebhookAck:
    """Messages and delivery updates from Meta. The signature (HMAC-SHA256 of the raw body with
    WHATSAPP_APP_SECRET) must match (401 otherwise). Answers at once; each new message is handled
    after the answer, and a repeated message id is handled only once."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_WEBHOOK_BYTES:
            raise ApiError(413, "too_large", "The webhook body is too large")
    received = await whatsapp.receive(bytes(body), signature)
    if received:
        background.add_task(whatsapp.process, received)
    return WebhookAck(new_messages=len(received))
