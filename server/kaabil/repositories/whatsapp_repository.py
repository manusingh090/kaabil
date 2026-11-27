"""WhatsApp: the only code that reads or writes `whatsapp_inbound` and `whatsapp_statuses`."""

from __future__ import annotations

from pymongo.errors import DuplicateKeyError

from kaabil.models import WhatsAppInbound, WhatsAppStatus
from kaabil.models.whatsapp import InboundStatus
from kaabil.repositories.mongo import Db, to_mongo
from kaabil.shared.common import utcnow


class WhatsAppRepository:
    def __init__(self, db: Db) -> None:
        self._inbound = db[WhatsAppInbound.collection]
        self._statuses = db[WhatsAppStatus.collection]

    async def add_inbound(self, message: WhatsAppInbound) -> bool:
        """Record a received message. False when its WhatsApp id was already recorded (a retry)."""
        try:
            await self._inbound.insert_one(to_mongo(message))
        except DuplicateKeyError:
            return False
        return True

    async def get_inbound(self, wa_message_id: str) -> WhatsAppInbound | None:
        raw = await self._inbound.find_one({"wa_message_id": wa_message_id})
        return WhatsAppInbound.model_validate(raw) if raw else None

    async def finish_inbound(
        self, wa_message_id: str, status: InboundStatus, handler: str | None, error: str | None = None
    ) -> None:
        now = utcnow()
        await self._inbound.update_one(
            {"wa_message_id": wa_message_id},
            {
                "$set": {
                    "status": status,
                    "handler": handler,
                    "error": error,
                    "handled_at": now,
                    "updated_at": now,
                }
            },
        )

    async def add_status(self, status: WhatsAppStatus) -> bool:
        """Record a delivery update. False when the same message and status was already recorded."""
        try:
            await self._statuses.insert_one(to_mongo(status))
        except DuplicateKeyError:
            return False
        return True
