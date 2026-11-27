"""Stored files: the kinds, what each kind may hold, and checks on the bytes themselves.

The content type a phone sends is only a claim, so the first bytes must match it too.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

FileKind = Literal["document", "form", "filled_form", "proof_photo", "voice_note"]

MB = 1024 * 1024


@dataclass(frozen=True)
class FileRule:
    max_bytes: int
    content_types: frozenset[str]


PDF = "application/pdf"
JPEG = "image/jpeg"
PNG = "image/png"
WEBP = "image/webp"
WAV = "audio/wav"
MP3 = "audio/mpeg"
OGG = "audio/ogg"
WEBM = "audio/webm"
M4A = "audio/mp4"

FILE_RULES: dict[FileKind, FileRule] = {
    "document": FileRule(5 * MB, frozenset({PDF, JPEG, PNG})),  # marksheet, income proof, photo...
    "form": FileRule(5 * MB, frozenset({PDF})),  # a blank fillable form
    "filled_form": FileRule(15 * MB, frozenset({PDF})),  # the form plus the student's documents as pages
    "proof_photo": FileRule(8 * MB, frozenset({JPEG, PNG, WEBP})),
    "voice_note": FileRule(5 * MB, frozenset({WAV, MP3, OGG, WEBM, M4A})),
}

ALIASES = {
    "image/jpg": JPEG,
    "image/pjpeg": JPEG,
    "audio/x-wav": WAV,
    "audio/wave": WAV,
    "audio/vnd.wave": WAV,
    "audio/mp3": MP3,
    "audio/x-m4a": M4A,
    "audio/m4a": M4A,
}


def normalise_content_type(content_type: str) -> str:
    """`Image/JPG; charset=x` becomes `image/jpeg`."""
    base = content_type.split(";", 1)[0].strip().lower()
    return ALIASES.get(base, base)


def sniff(data: bytes) -> str | None:
    """The content type the first bytes show, or None when they match no allowed type."""
    if data.startswith(b"%PDF-"):
        return PDF
    if data.startswith(b"\xff\xd8\xff"):
        return JPEG
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return PNG
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return WEBP
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return WAV
    if data.startswith(b"OggS"):
        return OGG
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return WEBM
    if data[4:8] == b"ftyp":
        return M4A
    if data.startswith(b"ID3") or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0):
        return MP3
    return None


_UNSAFE = re.compile(r"[\x00-\x1f\x7f]")


def clean_file_name(name: str, max_length: int = 200) -> str:
    """The last part of a path, without control characters; `file` when nothing is left."""
    base = re.split(r"[\\/]", name)[-1]
    base = _UNSAFE.sub("", base).strip().lstrip(".")
    return base[:max_length] or "file"
