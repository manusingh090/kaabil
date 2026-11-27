from typing import Annotated

from fastapi import APIRouter, Query

from kaabil.controllers.deps import Notifiable, Notifications
from kaabil.core.http import ERRORS, roles
from kaabil.dto.notifications import NotificationOut, NotificationPage
from kaabil.shared.common import ObjectIdStr

router = APIRouter(tags=["notifications"], responses=ERRORS)
PEOPLE = roles("student", "teacher", "mentor")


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
