"""Webhook bodies shaped like Meta's samples (WhatsApp Cloud API, "Webhooks: messages")."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

PHONE_NUMBER_ID = "106540352242922"
APP_SECRET = "test-app-secret"
SENDER = "919800000001"  # wa_id: country code and number, no plus


def envelope(
    *, messages: list[dict[str, Any]] | None = None, statuses: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    value: dict[str, Any] = {
        "messaging_product": "whatsapp",
        "metadata": {"display_phone_number": "15550783881", "phone_number_id": PHONE_NUMBER_ID},
    }
    if messages is not None:
        value["contacts"] = [{"profile": {"name": "Sunita Patil"}, "wa_id": SENDER}]
        value["messages"] = messages
    if statuses is not None:
        value["statuses"] = statuses
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "102290129340398", "changes": [{"value": value, "field": "messages"}]}],
    }


def message(
    kind: str,
    part: dict[str, Any],
    msg_id: str = "wamid.HBgLMTY1MDM4Nzk0MzkVAgASGBQzQTRBNjU5OUFFRTAzODEwMTQ0RgA=",
) -> dict[str, Any]:
    return {"from": SENDER, "id": msg_id, "timestamp": "1744344496", "type": kind, **part}


TEXT = message("text", {"text": {"body": "Namaste, kaam hai?"}})
BUTTON = message(
    "interactive",
    {"interactive": {"type": "button_reply", "button_reply": {"id": "post_job", "title": "Post"}}},
    "wamid.button1",
)
TEMPLATE_BUTTON = message("button", {"button": {"payload": "stop", "text": "Stop"}}, "wamid.tbutton1")
LIST = message(
    "interactive",
    {
        "interactive": {
            "type": "list_reply",
            "list_reply": {"id": "progress", "title": "Progress", "description": "How Rahul is doing"},
        }
    },
    "wamid.list1",
)
AUDIO = message(
    "audio",
    {
        "audio": {
            "mime_type": "audio/ogg; codecs=opus",
            "sha256": "kdXeM1nCB/E9NVDNs1w8VJbw5U3c3pyCrFXRchLs+3Q=",
            "id": "1003383421387256",
            "voice": True,
        }
    },
    "wamid.audio1",
)
IMAGE = message(
    "image",
    {
        "image": {
            "caption": "Kaam ki photo",
            "mime_type": "image/jpeg",
            "sha256": "SfInY0gGc2Tq1ZB0Gzw9nUhP4D4uK+o3T9bH0wq2XzQ=",
            "id": "1479537139650973",
        }
    },
    "wamid.image1",
)
LOCATION = message(
    "location",
    {"location": {"latitude": 18.5204, "longitude": 73.8567, "name": "Shirur", "address": "Pune"}},
    "wamid.location1",
)
STICKER = message("sticker", {"sticker": {"mime_type": "image/webp", "id": "123"}}, "wamid.sticker1")

STATUS_READ = {
    "id": "wamid.outbound1",
    "status": "read",
    "timestamp": "1744344500",
    "recipient_id": SENDER,
}
STATUS_FAILED = {
    "id": "wamid.outbound2",
    "status": "failed",
    "timestamp": "1744344501",
    "recipient_id": SENDER,
    "errors": [{"code": 131047, "title": "Re-engagement message"}],
}


def signed(payload: dict[str, Any], secret: str = APP_SECRET) -> tuple[bytes, str]:
    body = json.dumps(payload).encode()
    return body, "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
