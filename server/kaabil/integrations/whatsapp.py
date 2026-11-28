"""Read one signed Twilio voice note. Never forward the account credentials to a media CDN."""

import base64
import io
import re
import subprocess
import wave
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from kaabil.integrations.sarvam import MAX_STT_SECONDS
from kaabil.shared.jobs import MAX_MEDIA_BYTES

SAMPLE_RATE = 16_000


class VoiceNoteError(ValueError):
    """A safe explanation for the employer."""


@dataclass(frozen=True)
class InboxEvent:
    fields: dict[str, str]
    signature: str
    receipt: str
    provider: str = "twilio"


class WebhookInbox:
    """Pull leased Twilio callbacks from the hosted receiver using an outbound connection."""

    def __init__(self, webhook_url: str, token: str):
        url = urlsplit(webhook_url)
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise ValueError("The hosted WhatsApp inbox needs a public HTTPS webhook URL")
        self.url = f"https://{url.netloc}/api/inbox"
        self.client = httpx.AsyncClient(timeout=15, headers={"Authorization": f"Bearer {token}"})

    async def next_event(self) -> InboxEvent | None:
        response = await self.client.post(self.url, json={})
        response.raise_for_status()
        if response.status_code == 204:
            return None
        data = response.json()
        return InboxEvent(
            data["fields"], data.get("signature", ""), data["receipt"], data.get("provider", "twilio")
        )

    async def ack(self, receipt: str) -> None:
        response = await self.client.post(self.url, json={"ack": receipt})
        response.raise_for_status()

    async def close(self) -> None:
        await self.client.aclose()


def media_id(account: str, message: str, url: str) -> str | None:
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme != "https" or parts.netloc.lower() not in {"api.twilio.com", "api.twilio.com:443"}:
        return None
    prefix = f"/2010-04-01/Accounts/{account}/Messages/{message}/Media/"
    if not parts.path.startswith(prefix):
        return None
    suffix = parts.path[len(prefix) :].removesuffix(".json")
    return suffix if re.fullmatch(r"ME[0-9a-fA-F]{32}", suffix) else None


def describe_media_link(account: str, message: str, url: str | None) -> str:
    """Describe an unrecognised signed field without logging any URL, identifier or query value."""
    if url is None:
        return "field absent"
    if not url.strip():
        return "field empty"
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError:
        return "invalid URL"
    if parts.scheme != "https" or parts.username is not None or parts.password is not None:
        return "unsupported URL"
    if host == "api.twilio.com":
        origin = "Twilio API"
    elif host.endswith((".twilio.com", ".twiliocdn.com")):
        origin = "Twilio host"
    else:
        origin = "other host"
    path = re.fullmatch(
        r"/2010-04-01/Accounts/(AC[0-9a-fA-F]{32})/Messages/((?:SM|MM)[0-9a-fA-F]{32})"
        r"/Media/(ME[0-9a-fA-F]{32})(?:\.json)?/?",
        parts.path,
    )
    shape = "other path"
    if path:
        acct = "same" if path[1] == account else "different"
        msg = "same" if path[2] == message else "different"
        shape = f"media resource, {acct} account, {msg} message"
    return f"{origin}, {shape}, query {'present' if parts.query else 'absent'}"


async def lookup_audio(account: str, token: str, message: str) -> str:
    """Resolve the one voice note through the documented Media list for this signed message."""
    url = f"https://api.twilio.com/2010-04-01/Accounts/{account}/Messages/{message}/Media.json"
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(url, auth=(account, token), params={"PageSize": 2})
    if response.status_code in (401, 403):
        raise VoiceNoteError(f"Twilio denied access to the recording (HTTP {response.status_code}).")
    if response.status_code == 404:
        raise VoiceNoteError("Twilio could not find the attachment for this message.")
    response.raise_for_status()
    data = response.json()
    rows = data.get("media_list", [])
    if len(rows) == 1 and not data.get("next_page_uri"):
        row = rows[0]
        sid = row.get("sid")
        if (
            row.get("account_sid") == account
            and row.get("parent_sid") == message
            and str(row.get("content_type")).lower().startswith("audio/")
            and isinstance(sid, str)
            and re.fullmatch(r"ME[0-9a-fA-F]{32}", sid)
        ):
            return sid
    raise VoiceNoteError("Twilio did not identify a single audio attachment for this message.")


async def download_vonage_note(url: str) -> bytes:
    """Read standard sandbox media from Vonage's media API, without account credentials."""

    def trusted_media_url(candidate: str) -> bool:
        try:
            parts = urlsplit(candidate)
        except ValueError:
            return False
        return (
            parts.scheme == "https"
            and re.fullmatch(r"api(?:-(?:eu|us|ap)(?:-\d+)?)?\.(?:nexmo|vonage)\.com", parts.netloc)
            is not None
            and re.fullmatch(r"/(?:v3/media|v1/files)/[A-Za-z0-9_-]+", parts.path) is not None
        )

    async with httpx.AsyncClient(timeout=18) as client:
        for _ in range(3):
            if not trusted_media_url(url):
                raise VoiceNoteError("The recording link did not match a supported Vonage media URL.")
            async with client.stream("GET", url) as response:
                if response.is_redirect:
                    url = response.headers.get("location", "")
                    continue
                if response.status_code in (401, 403, 404, 410):
                    raise VoiceNoteError(
                        f"Vonage could not release this recording (HTTP {response.status_code})."
                    )
                response.raise_for_status()
                return await read_note_bytes(response)
    raise VoiceNoteError("Unable to download this Vonage recording.")


async def read_note_bytes(response: httpx.Response) -> bytes:
    data = bytearray()
    async for chunk in response.aiter_bytes(65536):
        if len(data) + len(chunk) > MAX_MEDIA_BYTES:
            raise VoiceNoteError("Voice note exceeds 8 MB. Fill in the details or send a shorter note.")
        data.extend(chunk)
    return bytes(data)


async def download_note(account: str, token: str, message: str, media: str) -> bytes:
    url = f"https://api.twilio.com/2010-04-01/Accounts/{account}/Messages/{message}/Media/{media}"
    basic = base64.b64encode(f"{account}:{token}".encode()).decode()
    async with httpx.AsyncClient(timeout=15) as client:
        for hop in range(4):
            headers = {"Authorization": f"Basic {basic}"} if hop == 0 else {}
            async with client.stream("GET", url, headers=headers) as res:
                if res.is_redirect:
                    target = res.headers.get("location", "")
                    if urlsplit(target).scheme != "https":
                        raise VoiceNoteError("Unable to download this voice note securely.")
                    url = target
                    continue
                if res.status_code in (401, 403):
                    raise VoiceNoteError(f"Audio download was denied (HTTP {res.status_code}).")
                if res.status_code == 404:
                    raise VoiceNoteError("The recording could not be found (HTTP 404).")
                res.raise_for_status()
                return await read_note_bytes(res)
    raise VoiceNoteError("Unable to download this voice note.")


def decode_note(data: bytes) -> bytes:
    """Decode the WhatsApp container into bounded mono PCM, then write a seekable WAV for Sarvam."""
    result = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-protocol_whitelist",
            "pipe",
            "-format_whitelist",
            "ogg,wav,mp3,mov,aac,matroska,webm,amr,flac",
            "-i",
            "pipe:0",
            "-map",
            "0:a:0",
            "-t",
            str(MAX_STT_SECONDS + 1),
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "-f",
            "s16le",
            "pipe:1",
        ],
        input=data,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=15,
        check=False,
    )
    pcm = result.stdout
    if result.returncode or not pcm:
        raise VoiceNoteError("The audio could not be read. Enter the job details or send another note.")
    if len(pcm) > SAMPLE_RATE * 2 * MAX_STT_SECONDS:
        raise VoiceNoteError(
            "Voice notes must be 30 seconds or less. Enter the details or send a shorter note."
        )
    buf = io.BytesIO()
    with wave.open(buf, "wb") as writer:
        writer.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
        writer.writeframes(pcm)
    return buf.getvalue()
