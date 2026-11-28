"""Controllers: the HTTP endpoints, one file per area. Each answers 501 until it is built.

A controller reads the request, checks the role, calls one service and returns a DTO. No logic and
no database access here: it never imports repositories or models.

`ALL_ROUTERS` is what the app mounts.
"""

from fastapi import APIRouter

from kaabil.controllers import (
    auth,
    careers,
    chat,
    forms,
    jobs,
    map,
    mentors,
    missions,
    modules,
    money,
    notifications,
    profile,
    teacher,
    whatsapp,
)

ALL_ROUTERS: tuple[APIRouter, ...] = (
    auth.router,
    chat.router,
    profile.router,
    careers.router,
    money.router,
    teacher.router,
    missions.router,
    forms.router,
    notifications.router,
    whatsapp.router,
    mentors.router,
    modules.router,
    map.router,
    jobs.router,
    jobs.webhook_router,
)
