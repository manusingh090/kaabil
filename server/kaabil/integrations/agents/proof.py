"""Proof Checker (Village Missions): reads a mission photo and advises the teacher.

Code does what code can check: the photo's own record (EXIF) for GPS and time, a perceptual hash
(dHash) so a reused photo is flagged, and the file's metadata (camera, software, Content Credentials,
the IPTC "made by AI" label, prompts that image generators save) for signs the photo was made or edited by
AI. The vision model says whether the photo shows the task, whether faces are visible, and whether it
looks AI-made. None of this is proof: metadata can be stripped (forwarding on a chat app does) and no
detector is reliable, so every finding is advice. The teacher signs.
"""

from __future__ import annotations

import contextlib
import io
import logging
import re
import zlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol

from PIL import Image, ImageOps, UnidentifiedImageError

from kaabil.integrations.agents.others import PhotoCheckOut
from kaabil.shared.common import Model
from kaabil.shared.missions import HASH_BANDS, REUSE_DISTANCE

assert REUSE_DISTANCE < HASH_BANDS  # so two near-identical photos always share a band

logger = logging.getLogger(__name__)

MAX_SIDE = 1280
JPEG_QUALITY = 85
IST = timezone(timedelta(hours=5, minutes=30))
"""Phones write the photo's time without a zone; Kaabil's students are in India."""

_GPS_IFD = 0x8825
_EXIF_IFD = 0x8769
_DATETIME_ORIGINAL = 36867
_OFFSET_TIME = 0x9010
_OFFSET_TIME_ORIGINAL = 0x9011
_GPS_H_POSITIONING_ERROR = 31
_DATETIME = 306
_MAKE = 271
_MODEL = 272
_SOFTWARE = 305

AI_TOOLS: tuple[tuple[str, str], ...] = (
    ("compositewithtrainedalgorithmicmedia", "an AI edit (IPTC label)"),
    ("trainedalgorithmicmedia", "an AI generator (IPTC label)"),
    ("compositesynthetic", "an AI composite (IPTC label)"),
    ("midjourney", "Midjourney"),
    ("dall-e", "DALL-E"),
    ("dall\u00b7e", "DALL-E"),
    ("openai", "OpenAI"),
    ("chatgpt", "ChatGPT"),
    ("stable diffusion", "Stable Diffusion"),
    ("stablediffusion", "Stable Diffusion"),
    ("comfyui", "ComfyUI"),
    ("automatic1111", "Stable Diffusion (AUTOMATIC1111)"),
    ("novelai", "NovelAI"),
    ("adobe firefly", "Adobe Firefly"),
    ("ideogram", "Ideogram"),
    ("leonardo.ai", "Leonardo.Ai"),
    ("black forest labs", "FLUX"),
    ("google imagen", "Google Imagen"),
    ("gemini", "Google Gemini"),
    ("made with ai", "an AI tool"),
    ("ai generated", "an AI tool"),
    ("ai-generated", "an AI tool"),
)
"""Words in a photo's metadata that say an AI tool made it, with the name shown to the teacher.
Long, specific words only, so random bytes in an embedded thumbnail cannot match by chance."""

EDITORS = (
    "photoshop",
    "lightroom",
    "gimp",
    "snapseed",
    "picsart",
    "canva",
    "facetune",
    "pixlr",
    "remini",
    "fotor",
)
"""Editing apps that a Software tag may name. Editing is not cheating, but the teacher should know."""

AI_SIZES = frozenset(
    {
        (512, 512),
        (768, 768),
        (1024, 1024),
        (2048, 2048),
        (1024, 1792),
        (1792, 1024),
        (1024, 1536),
        (1536, 1024),
        (1344, 768),
        (768, 1344),
        (1152, 896),
        (896, 1152),
        (1216, 832),
        (832, 1216),
    }
)
"""Exact sizes image generators make. Phone cameras do not; a crop can, so this alone is only a hint."""


class PhotoError(ValueError):
    """The upload is not a photo we can read."""


class VisionApi(Protocol):
    async def see[T: Model](self, system: str, context: str, image_jpeg: bytes, schema: type[T]) -> T: ...


@dataclass(frozen=True)
class PhotoMeta:
    """What the file's own metadata says, read before it is stripped from the stored copy."""

    camera: str | None = None
    """Make and model, e.g. "samsung SM-A155F"; phones write them, screenshots and downloads rarely do."""
    software: str | None = None
    edited_with: str | None = None
    ai_tool: str | None = None
    """The AI tool the metadata names; None when it names none (which does not prove a real photo)."""
    content_credentials: bool = False
    """C2PA Content Credentials are present (some cameras and AI tools add them)."""
    width: int = 0
    height: int = 0

    @property
    def ai_size(self) -> bool:
        return (self.width, self.height) in AI_SIZES


@dataclass(frozen=True)
class Photo:
    jpeg: bytes
    """Upright, at most MAX_SIDE pixels, re-encoded without the photo record."""
    dhash: str
    lat: float | None
    lng: float | None
    taken_at: datetime | None
    meta: PhotoMeta = PhotoMeta()
    gps_accuracy_m: float | None = None
    """How sure the phone was of the location, in metres, when it wrote it (many phones do not)."""


def _ratio(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError, ZeroDivisionError):
        return float(value[0]) / float(value[1])


def _degrees(dms: Any, ref: Any) -> float | None:
    try:
        d, m, s = (_ratio(v) for v in dms)
    except (TypeError, ValueError, ZeroDivisionError, IndexError):
        return None
    value = d + m / 60 + s / 3600
    if str(ref).upper().startswith(("S", "W")):
        value = -value
    return round(value, 6)


def _gps(exif: Image.Exif) -> tuple[float | None, float | None]:
    gps = exif.get_ifd(_GPS_IFD)
    if not gps:
        return None, None
    lat = _degrees(gps.get(2), gps.get(1, "N"))
    lng = _degrees(gps.get(4), gps.get(3, "E"))
    if lat is None or lng is None or not (-90 <= lat <= 90 and -180 <= lng <= 180) or (lat, lng) == (0, 0):
        return None, None
    return lat, lng


def _gps_accuracy(exif: Image.Exif) -> float | None:
    gps = exif.get_ifd(_GPS_IFD)
    try:
        value = _ratio(gps.get(_GPS_H_POSITIONING_ERROR))
    except (TypeError, ValueError, ZeroDivisionError, IndexError):
        return None
    return round(value, 1) if 0 < value < 100_000 else None


def _zone(raw: Any) -> timezone | None:
    """An EXIF time offset such as "+05:30" or "-04:00"."""
    match = re.fullmatch(r"([+-])(\d{2}):(\d{2})", _text(raw) or "")
    if not match:
        return None
    sign = -1 if match[1] == "-" else 1
    delta = timedelta(hours=int(match[2]), minutes=int(match[3]))
    return timezone(sign * delta) if delta <= timedelta(hours=14) else None


def _taken_at(exif: Image.Exif) -> datetime | None:
    """When the photo was taken, in the time zone the phone wrote; India time when it wrote none."""
    ifd = exif.get_ifd(_EXIF_IFD)
    original = ifd.get(_DATETIME_ORIGINAL)
    raw = original or exif.get(_DATETIME)
    if not isinstance(raw, str):
        return None
    zone = _zone(ifd.get(_OFFSET_TIME_ORIGINAL if original else _OFFSET_TIME)) or IST
    try:
        return datetime.strptime(raw.strip("\x00 ").strip(), "%Y:%m:%d %H:%M:%S").replace(tzinfo=zone)
    except ValueError:
        return None


def _jpeg_metadata(data: bytes) -> bytes:
    """The APPn and comment segments of a JPEG (EXIF, XMP, C2PA), up to the start of the image data."""
    if data[:2] != b"\xff\xd8":
        return b""
    out, i = [], 2
    while i + 4 <= len(data) and data[i] == 0xFF:
        marker = data[i + 1]
        if marker == 0xDA:  # start of scan: the picture itself follows
            break
        if marker == 0x01 or 0xD0 <= marker <= 0xD8:
            i += 2
            continue
        length = int.from_bytes(data[i + 2 : i + 4], "big")
        if 0xE0 <= marker <= 0xEF or marker == 0xFE:
            out.append(data[i + 4 : i + 2 + length])
        i += 2 + length
    return b"\n".join(out)


def _png_metadata(data: bytes) -> bytes:
    """A PNG's text, XMP, EXIF and C2PA chunks (tEXt, iTXt, zTXt, eXIf, caBX)."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return b""
    out, i = [], 8
    while i + 8 <= len(data):
        length = int.from_bytes(data[i : i + 4], "big")
        kind = data[i + 4 : i + 8]
        body = data[i + 8 : i + 8 + length]
        if kind == b"IEND":
            break
        if kind == b"zTXt":
            key, _, rest = body.partition(b"\x00")
            with contextlib.suppress(zlib.error):
                body = key + b" " + zlib.decompress(rest[1:])
        if kind in {b"tEXt", b"iTXt", b"zTXt", b"eXIf", b"caBX"}:
            out.append(kind + b" " + body)
        i += 12 + length
    return b"\n".join(out)


def _text(value: Any) -> str | None:
    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    if not isinstance(value, str):
        return None
    value = value.strip("\x00 ").strip()
    return value[:80] or None


def read_meta(data: bytes, raw: Image.Image, exif: Image.Exif) -> PhotoMeta:
    """Camera, software, editing app, an AI tool named anywhere in the metadata, Content Credentials."""
    camera = " ".join(p for p in (_text(exif.get(_MAKE)), _text(exif.get(_MODEL))) if p) or None
    software = _text(exif.get(_SOFTWARE))
    blob = (_jpeg_metadata(data) or _png_metadata(data)).decode("utf-8", "replace").lower()
    for key, value in raw.info.items():  # WebP and others: Pillow's own reading of text and XMP
        if isinstance(value, (str, bytes)):
            text = value.decode("utf-8", "replace") if isinstance(value, bytes) else value
            blob += f"\n{key} {text}".lower()
    blob = re.sub(r"\s+", " ", blob)
    ai_tool = next((name for word, name in AI_TOOLS if word in blob), None)
    if ai_tool is None and "parameters" in blob and "steps:" in blob and "sampler:" in blob:
        ai_tool = "Stable Diffusion (its prompt is saved in the file)"
    lowered = (software or "").lower()
    edited = next((e for e in EDITORS if e in lowered), None)
    return PhotoMeta(
        camera=camera,
        software=software,
        edited_with=software if edited else None,
        ai_tool=ai_tool,
        content_credentials="c2pa" in blob,
        width=raw.width,
        height=raw.height,
    )


def dhash(image: Image.Image) -> str:
    """64-bit difference hash: is each pixel brighter than its right neighbour, on a 9x8 grey copy."""
    small = image.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = small.tobytes()  # one byte per pixel in L mode
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (px[row * 9 + col] > px[row * 9 + col + 1])
    return f"{bits:016x}"


def hash_distance(a: str, b: str) -> int:
    return (int(a, 16) ^ int(b, 16)).bit_count()


def read_photo(data: bytes) -> Photo:
    """GPS and time from the photo's record, then an upright, smaller copy without that record."""
    try:
        with Image.open(io.BytesIO(data)) as raw:
            raw.load()
            exif = raw.getexif()
            lat, lng = _gps(exif)
            taken_at = _taken_at(exif)
            accuracy = _gps_accuracy(exif) if lat is not None else None
            meta = read_meta(data, raw, exif)
            image = ImageOps.exif_transpose(raw).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise PhotoError("Send a photo (JPEG or PNG)") from exc
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=JPEG_QUALITY, optimize=True)
    return Photo(
        jpeg=out.getvalue(),
        dhash=dhash(image),
        lat=lat,
        lng=lng,
        taken_at=taken_at,
        meta=meta,
        gps_accuracy_m=accuracy,
    )


SYSTEM = """You check proof photos for Village Missions: small real tasks rural students do for their
village. Look only at what is visible in the photo. Answer:
- shows_task: "met" if the photo clearly shows what the task asks for, "not_met" if it clearly does
  not (for example a selfie, a screen, a blank or unrelated picture), "not_sure" otherwise.
- what_it_shows: one short plain sentence about what is visible. Never name or guess who a person is.
- faces_present: true if any person's face can be seen.
- looks_ai_made: "yes" only if there are clear signs the picture was made or heavily changed by an AI
  image tool: warped or nonsense lettering, melted or extra fingers, objects merging into each other,
  impossible shadows or reflections, plastic-smooth skin or surfaces, a too-perfect staged look. "no" if
  it looks like an ordinary phone photo. "not_sure" otherwise. Real village photos are often blurry,
  dark or badly framed: that is not a sign of AI.
- ai_clues: the signs you saw, in a few words, or "" when there are none.
You only advise. A teacher decides."""


async def check_photo(
    api: VisionApi | None, mission_title: str, photo_shows: str, jpeg: bytes
) -> PhotoCheckOut | None:
    """The vision model's view of the photo; None when the check is unavailable (the teacher decides)."""
    if api is None:
        return None
    context = f"Task: {mission_title}\nThe photo should show: {photo_shows}"
    try:
        return await api.see(SYSTEM, context, jpeg, PhotoCheckOut)
    except Exception as exc:  # any provider failure leaves the decision to the teacher
        logger.warning("Proof Checker photo check failed: %s", type(exc).__name__)
        return None
