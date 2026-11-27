"""WhatsApp webhook end to end with MongoDB: Meta's handshake, the signature, one handling per
message id, statuses, routing to handlers, and no full phone number in the database."""

from collections.abc import Iterator, Sequence
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from kaabil.core.config import Settings, WhatsAppSettings
from kaabil.integrations.whatsapp import Button, InboundMessage, ListSection
from kaabil.main import create_app
from kaabil.services.whatsapp_service import COMING_SOON, Sender, WhatsAppService
from tests import whatsapp_payloads as p
from tests.conftest import MONGO_URL

VERIFY_TOKEN = "verify-me-123"
PHONE = "+919800000001"


class FakeSender:
    """Stands in for WhatsAppClient; records what would be sent."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.texts: list[tuple[str, str]] = []

    async def send_text(self, to: str, text: str) -> str:
        self.texts.append((to, text))
        return f"wamid.out{len(self.texts)}"

    async def send_template(self, to: str, name: str, language: str, parameters: Sequence[str] = ()) -> str:
        raise NotImplementedError

    async def send_buttons(
        self, to: str, body: str, buttons: Sequence[Button], *, header: str | None = None
    ) -> str:
        raise NotImplementedError

    async def send_list(
        self, to: str, body: str, button: str, sections: Sequence[ListSection], *, header: str | None = None
    ) -> str:
        raise NotImplementedError

    async def send_audio(self, to: str, audio: bytes, mime_type: str) -> str:
        raise NotImplementedError

    async def aclose(self) -> None:
        pass


class RecordingHandler:
    def __init__(self, name: str, phone_hash: str | None = None, fail: bool = False) -> None:
        self.name = name
        self._hash = phone_hash
        self._fail = fail
        self.seen: list[tuple[InboundMessage, Sender]] = []

    async def match(self, sender: Sender) -> bool:
        return self._hash is None or sender.phone_hash == self._hash

    async def handle(self, message: InboundMessage, sender: Sender) -> None:
        self.seen.append((message, sender))
        if self._fail:
            raise RuntimeError("bot crashed")


def settings_for(db: str, *, token: str | None = "test-token", secret: str | None = p.APP_SECRET) -> Settings:
    return Settings(
        env="test",
        mongo_url=MONGO_URL,
        mongo_db=db,
        whatsapp=WhatsAppSettings(
            token=token,
            phone_number_id=p.PHONE_NUMBER_ID,
            app_secret=secret,
            verify_token=VERIFY_TOKEN,
        ),
    )


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeSender:
    sender = FakeSender()
    monkeypatch.setattr("kaabil.services.whatsapp_service.WhatsAppClient", lambda *a, **k: sender)
    return sender


@pytest.fixture
def client(mongo_db_name: str, fake: FakeSender) -> Iterator[TestClient]:
    with TestClient(create_app(settings_for(mongo_db_name))) as test_client:
        yield test_client


def service(client: TestClient) -> WhatsAppService:
    s: WhatsAppService = client.app.state.whatsapp  # type: ignore[attr-defined]
    return s


_mongo: list[MongoClient[dict[str, Any]]] = []


@pytest.fixture(autouse=True, scope="module")
def _close_mongo() -> Iterator[None]:
    yield
    for mongo in _mongo:
        mongo.close()
    _mongo.clear()


def db(name: str) -> Any:
    """Read what the app stored (one client per module, closed at the end)."""
    if not _mongo:
        _mongo.append(MongoClient(MONGO_URL))
    return _mongo[0][name]


def post(client: TestClient, payload: dict[str, Any], header: str | None = "signed") -> Any:
    body, signature = p.signed(payload)
    headers = {"Content-Type": "application/json"}
    if header == "signed":
        headers["X-Hub-Signature-256"] = signature
    elif header is not None:
        headers["X-Hub-Signature-256"] = header
    return client.post("/whatsapp/webhook", content=body, headers=headers)


# ---------------------------------------------------------------- handshake


def test_verify_handshake(client: TestClient) -> None:
    params = {"hub.mode": "subscribe", "hub.verify_token": VERIFY_TOKEN, "hub.challenge": "1158201444"}
    response = client.get("/whatsapp/webhook", params=params)
    assert response.status_code == 200
    assert response.text == "1158201444"
    assert response.headers["content-type"].startswith("text/plain")
    assert client.get("/whatsapp/webhook", params={**params, "hub.verify_token": "wrong"}).status_code == 403
    assert client.get("/whatsapp/webhook", params={**params, "hub.mode": "unsubscribe"}).status_code == 403
    assert client.get("/whatsapp/webhook").status_code == 403


# ---------------------------------------------------------------- signature


def test_signature_is_required(client: TestClient, fake: FakeSender) -> None:
    payload = p.envelope(messages=[p.TEXT])
    assert post(client, payload, header=None).status_code == 401
    bad = post(client, payload, header="sha256=" + "0" * 64)
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "bad_signature"
    assert not fake.texts


def test_webhook_off_without_app_secret(mongo_db_name: str, fake: FakeSender) -> None:
    with TestClient(create_app(settings_for(mongo_db_name, secret=None, token=None))) as c:
        response = post(c, p.envelope(messages=[p.TEXT]))
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "whatsapp_unconfigured"


def test_bad_json_with_a_good_signature(client: TestClient) -> None:
    import hashlib
    import hmac

    body = b"not json"
    signature = "sha256=" + hmac.new(p.APP_SECRET.encode(), body, hashlib.sha256).hexdigest()
    response = client.post("/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": signature})
    assert response.status_code == 400


# ---------------------------------------------------------------- receiving


def test_text_gets_the_coming_soon_line_and_no_number_is_stored(
    client: TestClient, fake: FakeSender, mongo_db_name: str
) -> None:
    response = post(client, p.envelope(messages=[p.TEXT]))
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "new_messages": 1}
    assert fake.texts == [(PHONE, COMING_SOON)]
    rows = list(db(mongo_db_name).whatsapp_inbound.find())
    assert len(rows) == 1
    row = rows[0]
    assert (row["status"], row["handler"], row["kind"], row["phone_last4"]) == (
        "handled",
        "coming_soon",
        "text",
        "0001",
    )
    for collection in ("whatsapp_inbound", "whatsapp_statuses"):
        for doc in db(mongo_db_name)[collection].find():
            assert "9800000001" not in repr(doc), "only the hash and last 4 digits may be stored"
            assert "Namaste" not in repr(doc), "message text is not stored here"


def test_sender_hash_matches_the_users_hash(client: TestClient, mongo_db_name: str) -> None:
    """So a later phase can match a WhatsApp sender to a registered phone."""
    assert client.post("/auth/verify", json={"phone": PHONE, "code": "1234", "lang": "en"}).status_code == 200
    post(client, p.envelope(messages=[p.TEXT]))
    user = db(mongo_db_name).users.find_one()
    inbound = db(mongo_db_name).whatsapp_inbound.find_one()
    assert user["phone_hash"] == inbound["phone_hash"]


def test_a_retried_message_is_handled_once(client: TestClient, fake: FakeSender, mongo_db_name: str) -> None:
    payload = p.envelope(messages=[p.TEXT])
    assert post(client, payload).json()["new_messages"] == 1
    assert post(client, payload).json()["new_messages"] == 0
    assert len(fake.texts) == 1
    assert db(mongo_db_name).whatsapp_inbound.count_documents({}) == 1


@pytest.mark.parametrize(
    ("raw", "kind", "field", "value"),
    [
        (p.BUTTON, "button", "reply_id", "post_job"),
        (p.TEMPLATE_BUTTON, "button", "reply_id", "stop"),
        (p.LIST, "list", "reply_id", "progress"),
        (p.AUDIO, "audio", "media_id", "1003383421387256"),
        (p.IMAGE, "image", "media_id", "1479537139650973"),
        (p.LOCATION, "location", "kind", "location"),
        (p.STICKER, "unsupported", "raw_type", "sticker"),
    ],
)
def test_each_message_type_is_recorded(
    client: TestClient, mongo_db_name: str, raw: dict[str, Any], kind: str, field: str, value: str
) -> None:
    handler = RecordingHandler("all")
    service(client).register(handler)
    assert post(client, p.envelope(messages=[raw])).json()["new_messages"] == 1
    row = db(mongo_db_name).whatsapp_inbound.find_one()
    assert row["kind"] == kind and row[field] == value
    assert handler.seen[0][0].kind == kind


def test_statuses_are_recorded_once(client: TestClient, mongo_db_name: str) -> None:
    payload = p.envelope(statuses=[p.STATUS_READ, p.STATUS_FAILED])
    assert post(client, payload).json()["new_messages"] == 0
    post(client, payload)
    rows = {r["wa_message_id"]: r for r in db(mongo_db_name).whatsapp_statuses.find()}
    assert set(rows) == {"wamid.outbound1", "wamid.outbound2"}
    assert rows["wamid.outbound2"]["error_code"] == 131047
    assert rows["wamid.outbound1"]["phone_last4"] == "0001"


# ---------------------------------------------------------------- routing


def test_messages_go_to_the_first_matching_handler(
    client: TestClient, fake: FakeSender, mongo_db_name: str
) -> None:
    wa = service(client)
    parent_bot = RecordingHandler("parent_bot", phone_hash=wa.sender_of(PHONE).phone_hash)
    other_bot = RecordingHandler("other_bot", phone_hash=wa.sender_of("+919811111111").phone_hash)
    wa.register(other_bot)
    wa.register(parent_bot)
    post(client, p.envelope(messages=[p.TEXT]))
    assert len(parent_bot.seen) == 1 and not other_bot.seen
    message, sender = parent_bot.seen[0]
    assert sender.phone == PHONE and sender.profile_name == "Sunita Patil"
    assert message.text == "Namaste, kaam hai?"
    assert not fake.texts, "the default handler is not used when a bot matches"
    assert db(mongo_db_name).whatsapp_inbound.find_one()["handler"] == "parent_bot"


def test_a_failing_handler_is_recorded_and_meta_still_gets_200(
    client: TestClient, mongo_db_name: str
) -> None:
    service(client).register(RecordingHandler("broken", fail=True))
    response = post(client, p.envelope(messages=[p.TEXT]))
    assert response.status_code == 200
    row = db(mongo_db_name).whatsapp_inbound.find_one()
    assert (row["status"], row["handler"], row["error"]) == ("failed", "broken", "RuntimeError")


def test_handler_names_are_unique(client: TestClient) -> None:
    service(client).register(RecordingHandler("bot"))
    with pytest.raises(ValueError, match="already registered"):
        service(client).register(RecordingHandler("bot"))


def test_no_reply_when_sending_is_not_configured(mongo_db_name: str, fake: FakeSender) -> None:
    with TestClient(create_app(settings_for(mongo_db_name, token=None))) as c:
        assert service(c).sender is None
        assert post(c, p.envelope(messages=[p.TEXT])).status_code == 200
    assert not fake.texts
    assert db(mongo_db_name).whatsapp_inbound.find_one()["status"] == "handled"
