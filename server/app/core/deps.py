"""FastAPI dependencies: DB session, settings, providers, current user, role guards."""
from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.errors import AppError, forbidden
from app.core.roles import Cap, Role, capabilities_for
from app.core.security import decode_access_token
from app.models import User
from app.providers import Providers


def get_db(request: Request) -> Iterator[Session]:
    session: Session = request.app.state.sessionmaker()
    try:
        yield session
    finally:
        session.close()


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_providers(request: Request) -> Providers:
    return request.app.state.providers


_bearer = HTTPBearer(auto_error=False)

DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
ProvidersDep = Annotated[Providers, Depends(get_providers)]


def current_user(
    db: DbDep,
    settings: SettingsDep,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if creds is None:
        raise AppError(401, "unauthenticated", "Missing bearer token")
    claims = decode_access_token(creds.credentials, settings)
    try:
        user = db.get(User, uuid.UUID(claims["sub"]))
    except (KeyError, ValueError) as exc:
        raise AppError(401, "invalid_token", "Invalid access token") from exc
    if user is None:
        raise AppError(401, "invalid_token", "User no longer exists")
    return user


UserDep = Annotated[User, Depends(current_user)]


def require_roles(*roles: Role) -> Callable[..., User]:
    allowed = {str(r) for r in roles}

    def guard(user: UserDep) -> User:
        if user.role not in allowed:
            raise forbidden(f"Only {', '.join(sorted(allowed))} can do this")
        return user

    return guard


def require_capability(cap: Cap) -> Callable[..., User]:
    """Capability check (app.core.roles.CAPABILITIES): e.g. a panchayat may post missions but not job openings."""

    def guard(user: UserDep) -> User:
        if cap not in capabilities_for(user.role, user.partner_type):
            raise forbidden(f"Your account type cannot do this ({cap})")
        return user

    return guard


StudentDep = Annotated[User, Depends(require_roles(Role.STUDENT))]
TeacherDep = Annotated[User, Depends(require_roles(Role.TEACHER, Role.ADMIN))]
PartnerDep = Annotated[User, Depends(require_roles(Role.PARTNER, Role.ADMIN))]
AdminDep = Annotated[User, Depends(require_roles(Role.ADMIN))]
