from typing import Annotated

from fastapi import APIRouter, Query, Response

from kaabil.controllers.deps import Notifiable, Notifications
from kaabil.core.http import ERRORS, roles
from kaabil.dto.notifications import DeviceIn, DeviceOut, NotificationOut, NotificationPage
from kaabil.shared.common import ObjectIdStr

router = APIRouter(tags=["notifications"], responses=ERRORS)
PEOPLE = roles("student", "teacher", "mentor")


@router.post("/devices", response_model=DeviceOut, openapi_extra=PEOPLE)
async def register_device(body: DeviceIn, me: Notifiable, notes: Notifications) -> DeviceOut:
    """Save this device's FCM token so push reaches it. Safe to repeat; a token already saved for another
    account moves to this one (same device, new login)."""
    return await notes.register_device(me.id, body)


@router.delete("/devices/{token}", status_code=204, openapi_extra=PEOPLE)
async def remove_device(token: str, me: Notifiable, notes: Notifications) -> Response:
    """Stop push to this device (for example at logout). 404 when the token is not yours."""
    await notes.remove_device(me.id, token)
    return Response(status_code=204)


@router.get("/notifications", response_model=NotificationPage, openapi_extra=PEOPLE)
async def my_notifications(
    me: Notifiable,
    notes: Notifications,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    before: ObjectIdStr | None = None,
) -> NotificationPage:
    """Your notifications on every channel, newest first. For older ones pass `next_before` as `before`."""
    return await notes.page(me.id, limit=limit, before=before)


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut, openapi_extra=PEOPLE)
async def read_notification(notification_id: str, me: Notifiable, notes: Notifications) -> NotificationOut:
    """Mark one of your notifications read. Safe to repeat; 404 for anyone else's."""
    return await notes.mark_read(me.id, notification_id)
