"""Notifications the signed-in person sees in the app."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from kaabil.shared.common import Model, ObjectIdStr
from kaabil.shared.notifications import (
    Channel,
    NotificationStatus,
    NotificationValues,
    TextKey,
)


class NotificationOut(Model):
    id: ObjectIdStr
    kind: str = Field(examples=["deadline"])
    channel: Channel
    text_key: TextKey
    values: NotificationValues = Field(description="Fill these into the text for `text_key`")
    status: NotificationStatus
    created_at: datetime
    sent_at: datetime | None = None
    read_at: datetime | None = None


class NotificationPage(Model):
    items: list[NotificationOut] = Field(description="Newest first")
    next_before: ObjectIdStr | None = Field(
        None, description="Pass as `before` for the next (older) page; None on the last page"
    )
