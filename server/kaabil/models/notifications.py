"""Notifications, the phones that receive push, and the background jobs the worker runs."""

from __future__ import annotations

from datetime import datetime
from typing import Any, ClassVar, Self

from pydantic import Field, model_validator

from kaabil.models.base import Document, Index, UserDoc
from kaabil.shared.common import ObjectIdStr, utcnow
from kaabil.shared.notifications import (
    Channel,
    DevicePlatform,
    JobKind,
    JobStatus,
    NotificationKey,
    NotificationStatus,
    NotificationValues,
    TextKey,
)


class Notification(UserDoc):
    """One message to one person on one channel.

    The recipient is a user (`user_id`) or, for people without an account such as parents, a phone
    (`phone_hash` + `phone_last4`, never the number itself). `key` is unique: making the same
    notification again returns the stored one and never sends it twice, also after a restart.
    The text is not stored; it is written from `text_key` and `values` in the reader's language.
    """

    collection: ClassVar[str] = "notifications"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="key_unique", keys=(("key", 1),), unique=True),
        Index(
            name="user_newest",
            keys=(("user_id", 1), ("_id", -1)),
            partial_filter={"user_id": {"$type": "string"}},
        ),
        Index(name="channel_status", keys=(("channel", 1), ("status", 1), ("created_at", 1))),
    )

    key: NotificationKey
    user_id: ObjectIdStr | None = None
    phone_hash: str | None = Field(None, min_length=32, max_length=128)
    phone_last4: str | None = Field(None, pattern=r"^\d{4}$")
    channel: Channel
    kind: JobKind = Field(description="What it is about, e.g. deadline, mission, mentor_reply")
    text_key: TextKey
    values: NotificationValues = Field(default_factory=dict)
    status: NotificationStatus = "queued"
    error: str | None = Field(None, max_length=500, description="Why sending failed; never shown to users")
    sent_at: datetime | None = None
    read_at: datetime | None = None

    @model_validator(mode="after")
    def _one_recipient(self) -> Self:
        if (self.user_id is None) == (self.phone_hash is None):
            raise ValueError("A notification goes to a user_id or a phone_hash, exactly one")
        if (self.phone_hash is None) != (self.phone_last4 is None):
            raise ValueError("phone_hash and phone_last4 go together")
        if self.phone_hash is not None and self.channel != "whatsapp":
            raise ValueError("A phone without an account can only get WhatsApp")
        return self


class Device(UserDoc):
    """A phone or browser that receives push. An FCM token belongs to one device, so it is unique:
    when another account logs in on the same device, the token moves to that account."""

    collection: ClassVar[str] = "devices"
    indexes: ClassVar[tuple[Index, ...]] = (
        Index(name="token_unique", keys=(("token", 1),), unique=True),
        Index(name="user", keys=(("user_id", 1),)),
    )

    user_id: ObjectIdStr
    token: str = Field(min_length=1, max_length=4096, repr=False)
    platform: DevicePlatform
    last_seen: datetime = Field(default_factory=utcnow)


class Job(Document):
    """A piece of background work for the worker (`python -m kaabil.worker`).

    A worker claims a due job by setting `lease_token` and `lease_until`; no other worker takes it until
    the lease ends. A failed run is retried later with a growing wait, up to `max_attempts`. A job with
    `every_s` repeats: after each run it waits for its next turn. Recurring jobs have a stable `_id`
    (such as "heartbeat"), so scheduling one again changes nothing.
    """

    collection: ClassVar[str] = "jobs"
    indexes: ClassVar[tuple[Index, ...]] = (Index(name="due", keys=(("status", 1), ("run_at", 1))),)

    id: str = Field(alias="_id", min_length=1, max_length=128)
    kind: JobKind
    payload: dict[str, Any] = Field(default_factory=dict)
    status: JobStatus = "pending"
    run_at: datetime = Field(default_factory=utcnow)
    every_s: int | None = Field(None, ge=1, description="Repeat this often; None runs once")
    attempts: int = Field(0, ge=0, description="Tries since the last success")
    max_attempts: int = Field(5, ge=1)
    lease_token: str | None = None
    lease_until: datetime | None = None
    last_error: str | None = Field(None, max_length=500)
    done_at: datetime | None = Field(None, description="When it finished (a recurring job: its last success)")
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
