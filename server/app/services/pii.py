"""Strip personal identifiers before any text leaves for an LLM."""
import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
# 12 digits, optionally grouped 4-4-4 (Aadhaar). Checked before phones.
_AADHAAR = re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")
# Indian mobile numbers with optional +91 / 0 prefix and common separators.
_PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")


def strip_pii(text: str) -> str:
    if not text:
        return text
    text = _EMAIL.sub("[email]", text)
    text = _AADHAAR.sub("[id-number]", text)
    return _PHONE.sub("[phone]", text)
