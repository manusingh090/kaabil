"""Firebase Cloud Messaging (FCM) HTTP v1 client: push one message to one device token. HTTP only, no logic.

API reference: https://firebase.google.com/docs/reference/fcm/rest/v1/projects.messages/send
- POST https://fcm.googleapis.com/v1/projects/{project_id}/messages:send  JSON {"message": {...}}
- Auth: an OAuth2 access token from a service account (https://developers.google.com/identity/protocols/oauth2/service-account):
  a JWT signed with the account's RS256 key is exchanged at its `token_uri` for a token valid about an hour.
- An unknown or expired device token answers 404 (`errorCode` UNREGISTERED); the caller removes it.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType
from typing import Any, Self

import httpx
import jwt

FCM_URL = "https://fcm.googleapis.com"
SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
GRANT_TYPE = "urn:ietf:params:oauth:grant-type:jwt-bearer"
TOKEN_LIFETIME_S = 3600
REFRESH_EARLY_S = 120


class FcmError(Exception):
    """Sending failed. `unregistered` means the device token is gone for good and should be removed."""

    def __init__(self, message: str, status: int | None = None, *, unregistered: bool = False) -> None:
        super().__init__(message)
        self.status = status
        self.unregistered = unregistered


@dataclass(frozen=True)
class ServiceAccount:
    client_email: str
    private_key: str = field(repr=False)
    token_uri: str = "https://oauth2.googleapis.com/token"

    @classmethod
    def from_file(cls, path: str | Path) -> ServiceAccount:
        """Read a Firebase service-account JSON key (Project settings, Service accounts)."""
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
            return cls(
                client_email=raw["client_email"],
                private_key=raw["private_key"],
                token_uri=raw.get("token_uri") or cls.token_uri,
            )
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise ValueError(f"FCM service account file is unreadable or incomplete: {path}") from exc


class FcmClient:
    def __init__(
        self,
        project_id: str,
        account: ServiceAccount,
        *,
        timeout_s: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if not project_id:
            raise ValueError("FCM project id is missing (set FCM_PROJECT_ID)")
        self._project_id = project_id
        self._account = account
        self._clock = clock
        self._http = httpx.AsyncClient(timeout=timeout_s, transport=transport)
        self._token: str | None = None
        self._token_expires = 0.0
        self._token_lock = asyncio.Lock()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def send(
        self, token: str, data: Mapping[str, str], *, title: str | None = None, body: str | None = None
    ) -> str:
        """Send one message; returns FCM's message name. Raises FcmError."""
        message: dict[str, Any] = {"token": token, "data": dict(data)}
        if title is not None or body is not None:
            message["notification"] = {k: v for k, v in (("title", title), ("body", body)) if v is not None}
        access = await self._access_token()
        try:
            response = await self._http.post(
                f"{FCM_URL}/v1/projects/{self._project_id}/messages:send",
                json={"message": message},
                headers={"Authorization": f"Bearer {access}"},
            )
        except httpx.HTTPError as exc:
            raise FcmError(f"FCM could not be reached: {type(exc).__name__}") from exc
        if response.status_code == 401:
            self._token = None  # revoked or expired early; the next send fetches a new one
        if response.status_code != 200:
            code, status = _error_code(response)
            unregistered = code == "UNREGISTERED" or (response.status_code == 404 and status == "NOT_FOUND")
            raise FcmError(
                f"FCM answered {response.status_code} {code or status or ''}".strip(),
                response.status_code,
                unregistered=unregistered,
            )
        name = response.json().get("name")
        return name if isinstance(name, str) else ""

    async def _access_token(self) -> str:
        async with self._token_lock:
            now = self._clock()
            if self._token is not None and now < self._token_expires - REFRESH_EARLY_S:
                return self._token
            assertion = jwt.encode(
                {
                    "iss": self._account.client_email,
                    "scope": SCOPE,
                    "aud": self._account.token_uri,
                    "iat": int(now),
                    "exp": int(now) + TOKEN_LIFETIME_S,
                },
                self._account.private_key,
                algorithm="RS256",
            )
            try:
                response = await self._http.post(
                    self._account.token_uri, data={"grant_type": GRANT_TYPE, "assertion": assertion}
                )
            except httpx.HTTPError as exc:
                raise FcmError(f"Google sign-in could not be reached: {type(exc).__name__}") from exc
            if response.status_code != 200:
                raise FcmError(f"Google sign-in answered {response.status_code}", response.status_code)
            body = response.json()
            token = body.get("access_token")
            if not isinstance(token, str) or not token:
                raise FcmError("Google sign-in returned no access token")
            self._token = token
            self._token_expires = now + float(body.get("expires_in", TOKEN_LIFETIME_S))
            return token


def _error_code(response: httpx.Response) -> tuple[str | None, str | None]:
    """FCM's `errorCode` (e.g. UNREGISTERED) and Google's `status` (e.g. NOT_FOUND) from an error body."""
    try:
        error = response.json().get("error", {})
    except ValueError:
        return None, None
    if not isinstance(error, dict):
        return None, None
    code = None
    for detail in error.get("details") or []:
        if isinstance(detail, dict) and isinstance(detail.get("errorCode"), str):
            code = detail["errorCode"]
    status = error.get("status") if isinstance(error.get("status"), str) else None
    return code, status
