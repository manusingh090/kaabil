"""JWT, phone hashing and field encryption."""
import base64
import hashlib
import hmac
import re
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.config import Settings
from app.core.errors import AppError

_NON_DIGITS = re.compile(r"\D")


def normalize_phone(raw: str) -> str:
    """Return E.164 (+91XXXXXXXXXX). Bare 10-digit numbers are treated as Indian."""
    digits = _NON_DIGITS.sub("", raw or "")
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10:
        digits = "91" + digits
    if not 11 <= len(digits) <= 15:
        raise AppError(400, "invalid_phone", "Phone number is not valid")
    return "+" + digits


def hash_phone(phone: str, settings: Settings) -> str:
    normalized = normalize_phone(phone)
    return hmac.new(settings.phone_hash_salt.encode(), normalized.encode(), hashlib.sha256).hexdigest()


def _fernet(settings: Settings) -> Fernet:
    key = settings.field_encryption_key
    if not key:
        key = base64.urlsafe_b64encode(hashlib.sha256(f"fernet:{settings.jwt_secret}".encode()).digest()).decode()
    return Fernet(key)


def encrypt_field(value: str, settings: Settings) -> str:
    return _fernet(settings).encrypt(value.encode()).decode()


def decrypt_field(token: str | None, settings: Settings) -> str | None:
    if not token:
        return None
    try:
        return _fernet(settings).decrypt(token.encode()).decode()
    except InvalidToken:
        return None


def create_access_token(user_id: uuid.UUID, role: str, settings: Settings) -> str:
    now = datetime.now(timezone.utc)
    claims = {"sub": str(user_id), "role": role, "iat": now, "exp": now + timedelta(hours=settings.jwt_ttl_hours)}
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str, settings: Settings) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError as exc:
        raise AppError(401, "token_expired", "Session expired, log in again") from exc
    except jwt.InvalidTokenError as exc:
        raise AppError(401, "invalid_token", "Invalid access token") from exc


def sign_value(value: str, settings: Settings) -> str:
    return hmac.new(settings.jwt_secret.encode(), value.encode(), hashlib.sha256).hexdigest()


def verify_signed_value(value: str, signature: str, settings: Settings) -> bool:
    return hmac.compare_digest(sign_value(value, settings), signature or "")
