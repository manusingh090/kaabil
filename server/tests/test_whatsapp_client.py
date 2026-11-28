"""WhatsApp client (fake Meta through httpx.MockTransport), signature check and webhook parsing."""

import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

from kaabil.core.config import load_settings
from kaabil.integrations.whatsapp import (
    Button,
    ListRow,
    ListSection,
    WhatsAppAuthError,
    WhatsAppClient,
    WhatsAppError,
    WhatsAppLimitError,
    WhatsAppRateLimited,
    WhatsAppWindowClosed,
    mask_phone,
    parse_webhook,
    signature_ok,
)
from tests import whatsapp_payloads as p

Handler = Callable[[httpx.Request], httpx.Response]
TO = "+919800000001"
SENT = {
    "messaging_product": "whatsapp",
    "contacts": [{"wa_id": "919800000001"}],
    "messages": [{"id": "wamid.X"}],
}


def run[T](handler: Handler, call: Callable[[WhatsAppClient], Awaitable[T]]) -> T:
    async def go() -> T:
        async with WhatsAppClient(
            "secret-token", p.PHONE_NUMBER_ID, api_version="v23.0", transport=httpx.MockTransport(handler)
        ) as client:
            return await call(client)

    return asyncio.run(go())


def capture(seen: list[httpx.Request], response: dict[str, Any] = SENT) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=response)

    return handler


def no_network(request: httpx.Request) -> httpx.Response:
    raise AssertionError("nothing may be sent when a limit is broken")


# ---------------------------------------------------------------- settings


def test_settings_off_by_default_and_secrets_hidden() -> None:
    s = load_settings({})
    assert not s.whatsapp.can_send and not s.whatsapp.can_receive
    s = load_settings(
        {
            "WHATSAPP_TOKEN": "EAAG-token-123",
            "WHATSAPP_PHONE_NUMBER_ID": "1065",
            "WHATSAPP_APP_SECRET": "app-secret-456",
            "WHATSAPP_VERIFY_TOKEN": "verify-789",
            "WHATSAPP_API_VERSION": "v24.0",
        }
    )
    assert s.whatsapp.can_send and s.whatsapp.can_receive
    assert s.whatsapp.api_version == "v24.0"
    for secret in ("EAAG-token-123", "app-secret-456", "verify-789"):
        assert secret not in repr(s)


def test_prod_needs_the_app_secret_with_a_token() -> None:
    with pytest.raises(RuntimeError, match="WHATSAPP_APP_SECRET"):
        load_settings(
            {
                "ENV": "prod",
                "JWT_SECRET": "x" * 40,
                "PHONE_SALT": "real-salt",
                "DEV_OTP": "",
                "WHATSAPP_TOKEN": "t",
                "WHATSAPP_PHONE_NUMBER_ID": "1",
            }
        )


def test_client_needs_its_settings() -> None:
    with pytest.raises(ValueError, match="WHATSAPP_TOKEN"):
        WhatsAppClient("", "1065")


# ---------------------------------------------------------------- sending


def test_send_text() -> None:
    seen: list[httpx.Request] = []
    assert run(capture(seen), lambda c: c.send_text(TO, "Namaste")) == "wamid.X"
    request = seen[0]
    assert request.url == f"https://graph.facebook.com/v23.0/{p.PHONE_NUMBER_ID}/messages"
    assert request.headers["Authorization"] == "Bearer secret-token"
    assert json.loads(request.content) == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": "919800000001",
        "type": "text",
        "text": {"preview_url": False, "body": "Namaste"},
    }


def test_send_template_with_parameters() -> None:
    seen: list[httpx.Request] = []
    run(capture(seen), lambda c: c.send_template(TO, "weekly_summary", "hi", ["Rahul", "2"]))
    assert json.loads(seen[0].content)["template"] == {
        "name": "weekly_summary",
        "language": {"code": "hi"},
        "components": [
            {"type": "body", "parameters": [{"type": "text", "text": "Rahul"}, {"type": "text", "text": "2"}]}
        ],
    }


def test_send_buttons() -> None:
    seen: list[httpx.Request] = []
    buttons = [Button("accept", "Accept"), Button("no", "No")]
    run(capture(seen), lambda c: c.send_buttons(TO, "Rahul wants the job", buttons, header="Kaabil"))
    interactive = json.loads(seen[0].content)["interactive"]
    assert interactive["type"] == "button"
    assert interactive["header"] == {"type": "text", "text": "Kaabil"}
    assert interactive["action"]["buttons"][0] == {
        "type": "reply",
        "reply": {"id": "accept", "title": "Accept"},
    }


@pytest.mark.parametrize(
    "buttons",
    [
        [],
        [Button(str(i), f"B{i}") for i in range(4)],
        [Button("a", "x" * 21)],
        [Button("a", "Same"), Button("b", "Same")],
        [Button("", "Empty id")],
    ],
    ids=["none", "four", "long title", "same title", "empty id"],
)
def test_button_limits_are_enforced_before_sending(buttons: list[Button]) -> None:
    with pytest.raises(WhatsAppLimitError):
        run(no_network, lambda c: c.send_buttons(TO, "Body", buttons))


def test_send_list() -> None:
    seen: list[httpx.Request] = []
    rows = (ListRow("progress", "Progress", "How Rahul is doing"), ListRow("stop", "Stop"))
    run(capture(seen), lambda c: c.send_list(TO, "Choose", "Menu", [ListSection(rows, "Options")]))
    action = json.loads(seen[0].content)["interactive"]["action"]
    assert action == {
        "button": "Menu",
        "sections": [
            {
                "title": "Options",
                "rows": [
                    {"id": "progress", "title": "Progress", "description": "How Rahul is doing"},
                    {"id": "stop", "title": "Stop"},
                ],
            }
        ],
    }


@pytest.mark.parametrize(
    ("button", "sections"),
    [
        ("Menu", [ListSection(tuple(ListRow(str(i), f"Row {i}") for i in range(11)))]),
        (
            "Menu",
            [
                ListSection(tuple(ListRow(f"a{i}", "R") for i in range(6)), "A"),
                ListSection(tuple(ListRow(f"b{i}", "R") for i in range(5)), "B"),
            ],
        ),
        ("Menu", [ListSection((ListRow("a", "x" * 25),))]),
        ("Menu", [ListSection((ListRow("a", "Row", "d" * 73),))]),
        ("M" * 21, [ListSection((ListRow("a", "Row"),))]),
        ("Menu", [ListSection((ListRow("a", "A"),)), ListSection((ListRow("b", "B"),))]),
        ("Menu", [ListSection((ListRow("a", "A"), ListRow("a", "B")))]),
        ("Menu", []),
    ],
    ids=[
        "11 rows",
        "11 rows over sections",
        "row title",
        "description",
        "button",
        "no titles",
        "same id",
        "empty",
    ],
)
def test_list_limits_are_enforced_before_sending(button: str, sections: list[ListSection]) -> None:
    with pytest.raises(WhatsAppLimitError):
        run(no_network, lambda c: c.send_list(TO, "Body", button, sections))


def test_bad_recipient_and_long_text_are_refused() -> None:
    with pytest.raises(WhatsAppLimitError):
        run(no_network, lambda c: c.send_text("not-a-phone", "Hi"))
    with pytest.raises(WhatsAppLimitError):
        run(no_network, lambda c: c.send_text(TO, "x" * 4097))


def test_send_audio_uploads_then_sends_by_media_id() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/media"):
            return httpx.Response(200, json={"id": "4490709327384033"})
        return httpx.Response(200, json=SENT)

    assert run(handler, lambda c: c.send_audio(TO, b"OggS-voice", "audio/ogg")) == "wamid.X"
    upload, send = seen
    assert upload.url.path == f"/v23.0/{p.PHONE_NUMBER_ID}/media"
    assert b"OggS-voice" in upload.content and b"whatsapp" in upload.content
    assert json.loads(send.content)["audio"] == {"id": "4490709327384033"}


def test_wav_audio_is_refused() -> None:
    with pytest.raises(WhatsAppLimitError, match="audio/wav"):
        run(no_network, lambda c: c.send_audio(TO, b"RIFF", "audio/wav"))


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (400, 131047, WhatsAppWindowClosed),
        (429, 130429, WhatsAppRateLimited),
        (401, 190, WhatsAppAuthError),
        (400, 100, WhatsAppError),
    ],
)
def test_meta_errors_are_typed_and_hide_the_number(
    status: int, code: int, error: type[WhatsAppError]
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status,
            json={"error": {"message": "Recipient 919800000001 failed", "code": code, "fbtrace_id": "A"}},
        )

    with pytest.raises(error) as caught:
        run(handler, lambda c: c.send_text(TO, "Hi"))
    assert type(caught.value) is error
    assert caught.value.code == code and caught.value.status == status
    assert "9800000001" not in str(caught.value) and "secret-token" not in str(caught.value)


def test_network_failure_is_a_whatsapp_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    with pytest.raises(WhatsAppError, match="could not be reached"):
        run(handler, lambda c: c.send_text(TO, "Hi"))


# ---------------------------------------------------------------- media download


def media_handler(
    content: bytes, url: str, sha: str | None = None, seen: list[httpx.Request] | None = None
) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        if request.url.path == "/v23.0/1003383421387256":
            return httpx.Response(
                200,
                json={
                    "url": url,
                    "mime_type": "audio/ogg",
                    "sha256": sha or hashlib.sha256(content).hexdigest(),
                    "file_size": len(content),
                    "id": "1003383421387256",
                },
            )
        return httpx.Response(200, content=content)

    return handler


def test_download_media() -> None:
    seen: list[httpx.Request] = []
    url = "https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid=1003383421387256"
    media = run(media_handler(b"voice-bytes", url, seen=seen), lambda c: c.download_media("1003383421387256"))
    assert media.content == b"voice-bytes" and media.mime_type == "audio/ogg"
    assert all(r.headers["Authorization"] == "Bearer secret-token" for r in seen)
    assert str(seen[1].url) == url


def test_download_refuses_a_link_off_meta_hosts() -> None:
    seen: list[httpx.Request] = []
    with pytest.raises(WhatsAppError, match="unexpected link"):
        run(
            media_handler(b"x", "https://evil.example/steal", seen=seen),
            lambda c: c.download_media("1003383421387256"),
        )
    assert len(seen) == 1, "the token must not go to another host"


def test_download_checks_size_and_checksum() -> None:
    url = "https://lookaside.fbsbx.com/m"
    with pytest.raises(WhatsAppLimitError):
        run(media_handler(b"x" * 100, url), lambda c: c.download_media("1003383421387256", max_bytes=10))
    with pytest.raises(WhatsAppError, match="checksum"):
        run(media_handler(b"x", url, sha="0" * 64), lambda c: c.download_media("1003383421387256"))


# ---------------------------------------------------------------- signature and parsing


def test_signature() -> None:
    body, header = p.signed(p.envelope(messages=[p.TEXT]))
    assert signature_ok(body, header, p.APP_SECRET)
    assert not signature_ok(body + b" ", header, p.APP_SECRET), "the raw body is what is signed"
    assert not signature_ok(body, header, "other-secret")
    assert not signature_ok(body, None, p.APP_SECRET)
    assert not signature_ok(body, header.removeprefix("sha256="), p.APP_SECRET)
    assert not signature_ok(body, "sha256=zz", p.APP_SECRET)


def one(raw: dict[str, Any]) -> Any:
    events = parse_webhook(p.envelope(messages=[raw]), p.PHONE_NUMBER_ID)
    assert len(events.messages) == 1
    return events.messages[0]


def test_parse_text() -> None:
    m = one(p.TEXT)
    assert (m.kind, m.text, m.from_phone, m.profile_name) == (
        "text",
        "Namaste, kaam hai?",
        "+919800000001",
        "Sunita Patil",
    )
    assert m.sent_at.timestamp() == 1744344496
    assert "9800000001" not in repr(m) and "Namaste" not in repr(m)


def test_parse_replies() -> None:
    button = one(p.BUTTON)
    assert (button.kind, button.reply_id, button.reply_title) == ("button", "post_job", "Post")
    template = one(p.TEMPLATE_BUTTON)
    assert (template.kind, template.reply_id) == ("button", "stop")
    row = one(p.LIST)
    assert (row.kind, row.reply_id, row.reply_title) == ("list", "progress", "Progress")


def test_parse_media_and_location() -> None:
    audio = one(p.AUDIO)
    assert (audio.kind, audio.media_id, audio.voice) == ("audio", "1003383421387256", True)
    assert audio.mime_type == "audio/ogg; codecs=opus"
    image = one(p.IMAGE)
    assert (image.kind, image.media_id, image.text) == ("image", "1479537139650973", "Kaam ki photo")
    place = one(p.LOCATION)
    assert (place.kind, place.latitude, place.longitude, place.place_name) == (
        "location",
        18.5204,
        73.8567,
        "Shirur",
    )
    assert one(p.STICKER).kind == "unsupported"


def test_parse_statuses() -> None:
    events = parse_webhook(p.envelope(statuses=[p.STATUS_READ, p.STATUS_FAILED]), p.PHONE_NUMBER_ID)
    read, failed = events.statuses
    assert (read.message_id, read.status, read.recipient_phone) == (
        "wamid.outbound1",
        "read",
        "+919800000001",
    )
    assert (failed.status, failed.error_code) == ("failed", 131047)
    assert not events.messages


def test_parse_skips_other_numbers_and_junk() -> None:
    assert not parse_webhook(p.envelope(messages=[p.TEXT]), "another-number").messages
    assert not parse_webhook({"object": "page"}).messages
    assert not parse_webhook([1, 2]).messages
    broken = p.envelope(messages=[{"id": "wamid.1", "from": "not-digits", "type": "text"}, "junk"])  # type: ignore[list-item]
    assert not parse_webhook(broken, p.PHONE_NUMBER_ID).messages


def test_mask_phone() -> None:
    assert mask_phone("+919800000001") == "***0001"
