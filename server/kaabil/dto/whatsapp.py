"""WhatsApp webhook: what Kaabil answers Meta. The request bodies are Meta's and are read raw."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from kaabil.shared.common import Model


class WebhookAck(Model):
    status: Literal["ok"] = "ok"
    new_messages: int = Field(ge=0, description="Messages seen for the first time (retries count 0)")
