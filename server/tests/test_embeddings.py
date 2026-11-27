"""Embeddings client against a mock HTTP transport; no network calls."""

import asyncio
import json
import math
from collections.abc import Callable

import httpx
import pytest

from kaabil.core.config import load_settings
from kaabil.integrations.embeddings import (
    EmbeddingDimensionError,
    EmbeddingError,
    EmbeddingsClient,
    FakeEmbedder,
    is_current,
    text_hash,
)
from kaabil.services.embedding_service import make_embedder

Handler = Callable[[httpx.Request], httpx.Response]
DIM = 1024
INFINITE_VECTOR = '{"data": [{"index": 0, "embedding": [' + ", ".join(["1e999"] * DIM) + "]}]}"
"""JSON reads 1e999 as infinity, which httpx cannot write itself."""


def client(handler: Handler, batch_size: int = 2) -> EmbeddingsClient:
    return EmbeddingsClient(
        "https://embed.test/api/v1",
        "test-key",
        batch_size=batch_size,
        transport=httpx.MockTransport(handler),
    )


def answering(dim: int = DIM, reverse: bool = False) -> tuple[Handler, list[dict[str, object]]]:
    """A handler giving one vector per input (filled with the text length), and the bodies it saw."""
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body)
        assert request.url.path == "/api/v1/embeddings"
        assert request.headers["authorization"] == "Bearer test-key"
        data = [{"index": i, "embedding": [float(len(text))] * dim} for i, text in enumerate(body["input"])]
        if reverse:
            data.reverse()
        return httpx.Response(200, json={"data": data, "model": body["model"], "usage": {"prompt_tokens": 3}})

    return handler, seen


def test_batches_inputs_and_keeps_order() -> None:
    handler, seen = answering(reverse=True)
    texts = ["a", "bb", "ccc", "dddd", "eeeee"]
    vectors = asyncio.run(client(handler, batch_size=2).embed(texts))
    assert [b["input"] for b in seen] == [["a", "bb"], ["ccc", "dddd"], ["eeeee"]]
    assert all(b["model"] == "baai/bge-m3" and b["encoding_format"] == "float" for b in seen)
    assert [v[0] for v in vectors] == [1.0, 2.0, 3.0, 4.0, 5.0]
    assert all(len(v) == DIM for v in vectors)


def test_empty_list_makes_no_call() -> None:
    handler, seen = answering()
    assert asyncio.run(client(handler).embed([])) == []
    assert seen == []


def test_wrong_dimension_is_rejected() -> None:
    handler, _ = answering(dim=768)
    with pytest.raises(EmbeddingDimensionError, match="768"):
        asyncio.run(client(handler).embed(["phone repair"]))


@pytest.mark.parametrize(
    ("response", "status"),
    [
        (httpx.Response(401, json={"error": {"message": "bad key"}}), 401),
        (httpx.Response(503, text="down"), 503),
        (httpx.Response(200, text="not json"), None),
        (httpx.Response(200, json={"error": {"message": "no such model"}}), None),
        (httpx.Response(200, json={"data": []}), None),
        (httpx.Response(200, json={"data": [{"index": 0, "embedding": ["x"] * DIM}]}), None),
        (httpx.Response(200, json={"data": [{"index": 3, "embedding": [0.0] * DIM}]}), None),
        (httpx.Response(200, text=INFINITE_VECTOR), None),
    ],
)
def test_bad_answers_raise_typed_errors(response: httpx.Response, status: int | None) -> None:
    with pytest.raises(EmbeddingError) as caught:
        asyncio.run(client(lambda _: response).embed(["phone repair"]))
    assert caught.value.status == status


def test_network_errors_raise_typed_errors() -> None:
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(EmbeddingError, match="timed out"):
        asyncio.run(client(timeout).embed(["x"]))
    with pytest.raises(EmbeddingError, match="ConnectError"):
        asyncio.run(client(refused).embed(["x"]))


def test_empty_or_huge_text_is_refused_before_calling() -> None:
    handler, seen = answering()
    with pytest.raises(ValueError, match="empty"):
        asyncio.run(client(handler).embed(["ok", "   "]))
    with pytest.raises(ValueError, match="longer"):
        asyncio.run(client(handler).embed(["x" * 20_000]))
    assert seen == []


def test_text_hash_ignores_spacing_and_unicode_form_only() -> None:
    assert text_hash("I fix  phones\n") == text_hash("I fix phones")
    assert text_hash("é") == text_hash("é")  # same letter, two Unicode forms
    assert text_hash("I fix phones") != text_hash("I fix tractors")
    assert len(text_hash("x")) == 64


def test_is_current_needs_same_text_and_model() -> None:
    stored = text_hash("electronics repair")
    assert is_current(stored, "baai/bge-m3", "electronics  repair", "baai/bge-m3")
    assert not is_current(stored, "baai/bge-m3", "farming", "baai/bge-m3")
    assert not is_current(stored, "other/model", "electronics repair", "baai/bge-m3")
    assert not is_current(None, None, "electronics repair", "baai/bge-m3")


def test_fake_embedder_is_deterministic_unit_length() -> None:
    fake = FakeEmbedder(same_as={"I like fixing phones": "electronics repair"})
    a, b, c, d = asyncio.run(
        fake.embed(["electronics repair", "electronics repair", "farming", "I like fixing phones"])
    )
    assert a == b and a != c and a == d
    assert len(a) == DIM
    assert math.isclose(sum(x * x for x in a), 1.0)
    assert fake.calls == [["electronics repair", "electronics repair", "farming", "I like fixing phones"]]


def test_settings_default_to_openrouter_and_can_be_turned_off() -> None:
    assert make_embedder(load_settings({}).embeddings) is None  # no key: off
    s = load_settings({"OPENROUTER_API_KEY": "or-key"}).embeddings
    assert s.configured and s.api_url == "https://openrouter.ai/api/v1" and s.model == "baai/bge-m3"
    assert s.api_key == "or-key"
    assert load_settings({"OPENROUTER_API_KEY": "or", "EMBEDDING_API_KEY": "own"}).embeddings.api_key == "own"
    assert not load_settings({"OPENROUTER_API_KEY": "or", "EMBEDDING_API_URL": ""}).embeddings.configured
    embedder = make_embedder(s)
    assert embedder is not None and embedder.dim == DIM
    asyncio.run(embedder.aclose())
    with pytest.raises(ValueError, match="1024"):
        load_settings({"EMBEDDING_DIM": "768"})
