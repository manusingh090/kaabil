"""Verifiable credentials (Proof of Skill), signed with Ed25519 via PyNaCl."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
from datetime import datetime

from nacl.exceptions import BadSignatureError
from nacl.signing import SigningKey


def canonical(obj: dict) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class CredentialSigner:
    def __init__(self, seed: bytes, issuer: str) -> None:
        if len(seed) != 32:
            raise ValueError("Ed25519 seed must be 32 bytes")
        self._key = SigningKey(seed)
        self.issuer = issuer
        self.public_key_b64 = _b64url(bytes(self._key.verify_key))

    @classmethod
    def from_settings(cls, seed_b64: str, fallback_secret: str, issuer: str) -> "CredentialSigner":
        seed = base64.b64decode(seed_b64) if seed_b64 else hashlib.sha256(f"vc:{fallback_secret}".encode()).digest()
        return cls(seed, issuer)

    def sign(self, vc: dict) -> str:
        return _b64url(self._key.sign(canonical(vc)).signature)

    def verify(self, vc: dict, signature: str) -> bool:
        try:
            self._key.verify_key.verify(canonical(vc), _b64url_decode(signature))
            return True
        except (BadSignatureError, ValueError, binascii.Error, TypeError):
            return False


def build_vc(
    *,
    credential_id: str,
    issuer: str,
    subject_id: str,
    subject_name: str,
    skill_id: str | None,
    skill_name: str,
    evidence: dict,
    issued_at: datetime,
) -> dict:
    return {
        "@context": ["https://www.w3.org/ns/credentials/v2"],
        "id": f"urn:uuid:{credential_id}",
        "type": ["VerifiableCredential", "KaabilSkillCredential"],
        "issuer": issuer,
        "validFrom": issued_at.replace(microsecond=0).isoformat(),
        "credentialSubject": {
            "id": f"urn:uuid:{subject_id}",
            "name": subject_name,
            "skill": {"id": skill_id, "name": skill_name},
        },
        "evidence": evidence,
    }
