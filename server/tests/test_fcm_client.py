"""FCM HTTP v1 client with a fake Google: signed sign-in, cached access token, error mapping."""

import asyncio
import json
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from kaabil.integrations.fcm import SCOPE, FcmClient, FcmError, ServiceAccount

TOKEN_URI = "https://oauth2.example.test/token"


@pytest.fixture(scope="module")
def key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def account(key: rsa.RSAPrivateKey) -> ServiceAccount:
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    return ServiceAccount(client_email="push@kaabil-test.iam.example", private_key=pem, token_uri=TOKEN_URI)


class FakeGoogle:
    def __init__(self, key: rsa.RSAPrivateKey, send_status: int = 200, send_body: object = None) -> None:
        self.public = key.public_key()
        self.send_status = send_status
        self.send_body = send_body if send_body is not None else {"name": "projects/p/messages/1"}
        self.token_calls = 0
        self.sent: list[dict[str, object]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if str(request.url) == TOKEN_URI:
            self.token_calls += 1
            form = parse_qs(request.content.decode())
            assert form["grant_type"] == ["urn:ietf:params:oauth:grant-type:jwt-bearer"]
            claims = jwt.decode(
                form["assertion"][0],
                self.public,
                algorithms=["RS256"],
                audience=TOKEN_URI,
                options={"verify_exp": False, "verify_iat": False},  # the tests use a fake clock
            )
            assert claims["exp"] - claims["iat"] == 3600
            assert claims["iss"] == "push@kaabil-test.iam.example"
            assert claims["scope"] == SCOPE
            return httpx.Response(200, json={"access_token": f"tok{self.token_calls}", "expires_in": 3600})
        assert str(request.url) == "https://fcm.googleapis.com/v1/projects/kaabil-test/messages:send"
        assert request.headers["Authorization"].startswith("Bearer tok")
        self.sent.append(json.loads(request.content))
        return httpx.Response(self.send_status, json=self.send_body)


def make(key: rsa.RSAPrivateKey, google: FakeGoogle, clock: list[float]) -> FcmClient:
    return FcmClient(
        "kaabil-test", account(key), transport=httpx.MockTransport(google), clock=lambda: clock[0]
    )


def test_send_signs_in_once_and_reuses_the_token_until_it_nearly_expires(key: rsa.RSAPrivateKey) -> None:
    google = FakeGoogle(key)
    clock = [1_000_000.0]

    async def run() -> None:
        async with make(key, google, clock) as client:
            assert await client.send("device-1", {"kind": "deadline"}) == "projects/p/messages/1"
            await client.send("device-2", {"kind": "deadline"}, title="Kaabil", body="7 days left")
            assert google.token_calls == 1
            clock[0] += 3600 - 60  # inside the refresh margin
            await client.send("device-1", {"kind": "deadline"})
            assert google.token_calls == 2

    asyncio.run(run())
    assert google.sent[0] == {"message": {"token": "device-1", "data": {"kind": "deadline"}}}
    assert google.sent[1]["message"] == {
        "token": "device-2",
        "data": {"kind": "deadline"},
        "notification": {"title": "Kaabil", "body": "7 days left"},
    }


def test_unregistered_token_is_reported_as_such(key: rsa.RSAPrivateKey) -> None:
    body = {
        "error": {
            "code": 404,
            "status": "NOT_FOUND",
            "details": [
                {"@type": "type.googleapis.com/google.firebase.fcm.v1.FcmError", "errorCode": "UNREGISTERED"}
            ],
        }
    }
    google = FakeGoogle(key, send_status=404, send_body=body)

    async def run() -> None:
        async with make(key, google, [0.0]) as client:
            with pytest.raises(FcmError) as caught:
                await client.send("gone", {})
            assert caught.value.unregistered and caught.value.status == 404

    asyncio.run(run())


def test_other_errors_are_not_unregistered(key: rsa.RSAPrivateKey) -> None:
    google = FakeGoogle(key, send_status=503, send_body={"error": {"code": 503, "status": "UNAVAILABLE"}})

    async def run() -> None:
        async with make(key, google, [0.0]) as client:
            with pytest.raises(FcmError) as caught:
                await client.send("device", {})
            assert not caught.value.unregistered and caught.value.status == 503

    asyncio.run(run())


def test_service_account_file_is_read_and_a_bad_one_refused(tmp_path: Path, key: rsa.RSAPrivateKey) -> None:
    good = tmp_path / "sa.json"
    good.write_text(json.dumps({"client_email": "a@b.example", "private_key": account(key).private_key}))
    loaded = ServiceAccount.from_file(good)
    assert loaded.client_email == "a@b.example"
    assert loaded.token_uri == "https://oauth2.googleapis.com/token"
    assert "private_key" not in repr(loaded)
    bad = tmp_path / "bad.json"
    bad.write_text("{}")
    with pytest.raises(ValueError, match="unreadable or incomplete"):
        ServiceAccount.from_file(bad)
    with pytest.raises(ValueError):
        ServiceAccount.from_file(tmp_path / "missing.json")
