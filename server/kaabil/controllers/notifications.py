from typing import Annotated

from fastapi import APIRouter, Query

from kaabil.controllers.deps import Notifiable, Notifications
from kaabil.core.http import ERRORS, roles
from kaabil.dto.notifications import NotificationOut, NotificationPage, UnreadCount
from kaabil.shared.common import Lang, ObjectIdStr

router = APIRouter(tags=["notifications"], responses=ERRORS)
PEOPLE = roles("student", "teacher", "mentor")
TextLang = Annotated[Lang | None, Query(description="Language of `text`; the account's language if left out")]


@router.get("/notifications", response_model=NotificationPage, openapi_extra=PEOPLE)
async def my_notifications(
    me: Notifiable,
    notes: Notifications,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    before: ObjectIdStr | None = None,
    lang: TextLang = None,
) -> NotificationPage:
    """Your notifications on every channel, newest first, each written in your language with the screen
    a tap opens. For older ones pass `next_before` as `before`. Students always have two: start with
    Know me, and look for scholarships (made once)."""
    if me.role == "student":
        await notes.ensure_tips(me.id)
    return await notes.page(me.id, limit=limit, before=before, lang=lang)


@router.get("/notifications/unread-count", response_model=UnreadCount, openapi_extra=PEOPLE)
async def unread_count(me: Notifiable, notes: Notifications) -> UnreadCount:
    """How many of your notifications are not read yet: the number on the bell."""
    if me.role == "student":
        await notes.ensure_tips(me.id)
    return await notes.unread(me.id)


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut, openapi_extra=PEOPLE)
async def read_notification(
    notification_id: str, me: Notifiable, notes: Notifications, lang: TextLang = None
) -> NotificationOut:
    """Mark one of your notifications read. Safe to repeat; 404 for anyone else's."""
    return await notes.mark_read(me.id, notification_id, lang)
