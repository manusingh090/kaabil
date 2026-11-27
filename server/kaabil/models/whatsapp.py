"""WhatsApp: messages people sent to Kaabil's number, and what happened to messages Kaabil sent.

Phone numbers are never stored: only `phone_hash` (the same keyed hash as `users.phone_hash`, of the
E.164 number) and `phone_last4`. Message text, captions and locations are not stored here either;
the handler that owns a conversation decides what to keep.
"""

from __future__ import annotations

from datetime import datetime
from typing import ClassVar, Literal

from pydantic import Field

from kaabil.models.base import Index, UserDoc

InboundStatus = Literal["received", "handled", "failed"]


class WhatsAppInbound(UserDoc):
    """One message received on the webhook. The unique `wa_message_id` makes Meta's retries of the
    same message count once."""

    collection: ClassVar[str] = "whatsapp_inbound"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="wa_message_id_unique", keys=(("wa_message_id", 1),), unique=True),
        Index(name="sender_recent", keys=(("phone_hash", 1), ("received_at", -1))),
        Index(name="status_received", keys=(("status", 1), ("received_at", 1))),
    )

    wa_message_id: str = Field(min_length=1, max_length=256)
    phone_hash: str = Field(min_length=32, max_length=128)
    phone_last4: str = Field(pattern=r"^\d{4}$")
    kind: Literal["text", "button", "list", "audio", "image", "location", "unsupported"]
    raw_type: str = Field(max_length=40)
    sent_at: datetime
    received_at: datetime
    media_id: str | None = Field(
        None, max_length=128, description="Meta's id to download a voice note or photo"
    )
    reply_id: str | None = Field(None, max_length=256, description="Id of the tapped button or list row")
    status: InboundStatus = "received"
    handler: str | None = Field(None, max_length=64, description="Which handler took the message")
    error: str | None = Field(None, max_length=300, description="Error type when handling failed")
    handled_at: datetime | None = None


class WhatsAppStatus(UserDoc):
    """One delivery update (sent, delivered, read, failed) for a message Kaabil sent. One document
    per message and status, so retried webhooks are recorded once."""

    collection: ClassVar[str] = "whatsapp_statuses"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="message_status_unique", keys=(("wa_message_id", 1), ("status", 1)), unique=True),
    )

    wa_message_id: str = Field(min_length=1, max_length=256)
    status: Literal["sent", "delivered", "read", "failed"]
    phone_hash: str = Field(min_length=32, max_length=128)
    phone_last4: str = Field(pattern=r"^\d{4}$")
    at: datetime
    error_code: int | None = None
    error_title: str | None = Field(None, max_length=200)
