"""Controllers: the HTTP endpoints, one file per area. Each answers 501 until it is built.

A controller reads the request, checks the role, calls one service and returns a DTO. No logic and
no database access here: it never imports repositories or models.

`ALL_ROUTERS` is what the app mounts.
"""

from fastapi import APIRouter

from kaabil.controllers import (
    admin,
    auth,
    careers,
    chat,
    connect,
    eligibility,
    missions,
    partner,
    profile,
    teacher,
)

ALL_ROUTERS: tuple[APIRouter, ...] = (
    auth.router,
    chat.router,
    profile.router,
    careers.router,
    eligibility.router,
    missions.router,
    teacher.router,
    connect.router,
    partner.router,
    admin.router,
)
