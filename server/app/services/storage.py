"""Object storage for audio and photos: local disk (dev) or Supabase Storage."""
from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

import httpx

from app.config import Settings
from app.core.errors import AppError
from app.core.security import sign_value, verify_signed_value

ALLOWED_EXT = {
    "audio": {"wav", "m4a", "aac", "ogg", "opus", "mp3", "webm", "flac"},
    "photo": {"jpg", "jpeg", "png", "webp"},
}
_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9/_.-]{0,250}$")
UPLOAD_TTL_SECONDS = 15 * 60


class StorageError(RuntimeError):
    pass


def check_key(key: str) -> str:
    if not _KEY_RE.match(key or "") or ".." in key or "//" in key:
        raise AppError(400, "invalid_key", "Invalid storage key")
    return key


def new_key(kind: str, owner_id: uuid.UUID, ext: str) -> str:
    ext = ext.lower().lstrip(".")
    if kind not in ALLOWED_EXT or ext not in ALLOWED_EXT[kind]:
        raise AppError(400, "invalid_file_type", f"{kind} uploads must be one of: {sorted(ALLOWED_EXT.get(kind, []))}")
    return f"{kind}/{owner_id}/{uuid.uuid4()}.{ext}"


@dataclass
class SignedUpload:
    key: str
    upload_url: str
    method: str
    headers: dict
    expires_at: int


class Storage(Protocol):
    name: str

    def sign_upload(self, key: str, content_type: str) -> SignedUpload: ...
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def get(self, key: str) -> bytes: ...


class LocalStorage:
    name = "local"

    def __init__(self, root: Path, settings: Settings) -> None:
        self._root = Path(root)
        self._settings = settings

    def _path(self, key: str) -> Path:
        return self._root / check_key(key)

    def sign_upload(self, key: str, content_type: str) -> SignedUpload:
        expires = int(time.time()) + UPLOAD_TTL_SECONDS
        sig = sign_value(f"{key}:{expires}", self._settings)
        url = f"{self._settings.public_base_url}/uploads/local/{quote(key)}?exp={expires}&sig={sig}"
        return SignedUpload(key, url, "PUT", {"Content-Type": content_type}, expires)

    def verify_upload(self, key: str, exp: int, sig: str) -> bool:
        return exp >= int(time.time()) and verify_signed_value(f"{key}:{exp}", sig, self._settings)

    def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get(self, key: str) -> bytes:
        path = self._path(key)
        if not path.is_file():
            raise StorageError(f"object {key} not found")
        return path.read_bytes()


class SupabaseStorage:
    """Supabase Storage REST API (service role). Signed upload URLs let phones upload directly."""

    name = "supabase"

    def __init__(self, url: str, service_key: str, bucket: str, timeout: float = 30.0) -> None:
        self._base = url.rstrip("/") + "/storage/v1"
        self._headers = {"apikey": service_key, "Authorization": f"Bearer {service_key}"}
        self._bucket = bucket
        self._timeout = timeout

    def sign_upload(self, key: str, content_type: str) -> SignedUpload:
        check_key(key)
        try:
            response = httpx.post(f"{self._base}/object/upload/sign/{self._bucket}/{key}", headers=self._headers,
                                  timeout=self._timeout)
            response.raise_for_status()
            path = response.json()["url"]
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise StorageError(f"Supabase signed upload failed: {exc}") from exc
        return SignedUpload(key, f"{self._base}{path}", "PUT", {"Content-Type": content_type},
                            int(time.time()) + 2 * 60 * 60)

    def put(self, key: str, data: bytes, content_type: str) -> None:
        try:
            response = httpx.post(f"{self._base}/object/{self._bucket}/{check_key(key)}", content=data,
                                  headers={**self._headers, "Content-Type": content_type, "x-upsert": "true"},
                                  timeout=self._timeout)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise StorageError(f"Supabase upload failed: {exc}") from exc

    def get(self, key: str) -> bytes:
        try:
            response = httpx.get(f"{self._base}/object/{self._bucket}/{check_key(key)}", headers=self._headers,
                                 timeout=self._timeout)
            response.raise_for_status()
            return response.content
        except httpx.HTTPError as exc:
            raise StorageError(f"Supabase download failed: {exc}") from exc
