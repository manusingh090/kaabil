"""One router per area. `ALL_ROUTERS` is what the app mounts."""

from fastapi import APIRouter

from kaabil.api.routers import (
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
