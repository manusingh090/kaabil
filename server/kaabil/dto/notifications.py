"""Notifications the signed-in person sees in the app."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from kaabil.shared.common import Model, ObjectIdStr
from kaabil.shared.notification_texts import NotificationTarget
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
    values: NotificationValues = Field(description="What the text was written from")
    text: str = Field(description="The alert in the reader's language, written from `text_key` and `values`")
    target: NotificationTarget | None = Field(None, description="The screen a tap opens; None opens nothing")
    status: NotificationStatus
    created_at: datetime
    sent_at: datetime | None = None
    read_at: datetime | None = None


class NotificationPage(Model):
    items: list[NotificationOut] = Field(description="Newest first")
    next_before: ObjectIdStr | None = Field(
        None, description="Pass as `before` for the next (older) page; None on the last page"
    )


class UnreadCount(Model):
    count: int = Field(ge=0, description="Notifications not read yet, for the bell on Home")
