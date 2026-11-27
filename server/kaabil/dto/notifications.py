"""Notifications the signed-in person sees in the app, and the phones that receive push."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field

from kaabil.shared.common import Model, ObjectIdStr
from kaabil.shared.notifications import (
    Channel,
    DevicePlatform,
    NotificationStatus,
    NotificationValues,
    TextKey,
)


class DeviceIn(Model):
    token: str = Field(min_length=1, max_length=4096, description="The FCM registration token on this device")
    platform: DevicePlatform


class DeviceOut(Model):
    platform: DevicePlatform
    last_seen: datetime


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
