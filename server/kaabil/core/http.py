"""Pieces every router uses: errors, the bearer token, and who may call an endpoint."""

from __future__ import annotations

from typing import Annotated, Any, NoReturn

from fastapi import Depends, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from kaabil.shared.common import ErrorBody, ErrorOut, Role


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def not_built() -> NoReturn:
    """Placeholder body for an endpoint whose contract exists but whose logic does not yet."""
    raise ApiError(501, "not_implemented", "This endpoint is defined but not built yet")


async def api_error_handler(_: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, ApiError):
        raise exc
    body = ErrorOut(error=ErrorBody(code=exc.code, message=exc.message))
    return JSONResponse(status_code=exc.status, content=body.model_dump())


_bearer = HTTPBearer(auto_error=False, description="Token from POST /auth/verify")
Bearer = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
"""Declares the bearer token so the contract shows it. Checking it comes with the auth work."""

AUTH = [Depends(_bearer)]

ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorOut, "description": "Missing or invalid token"},
    403: {"model": ErrorOut, "description": "Your role may not call this"},
    404: {"model": ErrorOut, "description": "Record or conversation not found"},
    409: {"model": ErrorOut, "description": "Conflicting message, busy or closed conversation"},
    422: {"description": "Request did not match the schema"},
    503: {"model": ErrorOut, "description": "An external service is unavailable or unconfigured"},
    504: {"model": ErrorOut, "description": "Chat turn timed out; retry with the same message_id"},
    501: {"model": ErrorOut, "description": "Defined but not built yet"},
}


def roles(*allowed: Role | str) -> dict[str, Any]:
    """`x-roles` in the contract: who may call this. "public" means no token needed."""
    return {"x-roles": list(allowed)}
