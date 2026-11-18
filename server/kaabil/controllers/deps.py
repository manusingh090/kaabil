"""What controllers ask FastAPI for: services, and the logged-in person with a role check."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request

from kaabil.core.http import ApiError, Bearer
from kaabil.services.auth_service import AuthService, Principal, make_auth_service, unauthorized
from kaabil.services.user_service import UserService, make_user_service
from kaabil.shared.common import Role


def get_auth_service(request: Request) -> AuthService:
    return make_auth_service(request.app.state.db, request.app.state.settings)


def get_user_service(request: Request) -> UserService:
    return make_user_service(request.app.state.db)


async def current_user(
    credentials: Bearer, auth: Annotated[AuthService, Depends(get_auth_service)]
) -> Principal:
    if credentials is None:
        raise unauthorized("Log in first")
    return await auth.principal(credentials.credentials)


def require(*roles: Role) -> Callable[..., Awaitable[Principal]]:
    """A dependency that lets only these roles through (403 for anyone else)."""

    async def check(me: Annotated[Principal, Depends(current_user)]) -> Principal:
        if me.role not in roles:
            raise ApiError(403, "forbidden", "Your role may not do this")
        return me

    return check


Me = Annotated[Principal, Depends(current_user)]
Auth = Annotated[AuthService, Depends(get_auth_service)]
Users = Annotated[UserService, Depends(get_user_service)]
