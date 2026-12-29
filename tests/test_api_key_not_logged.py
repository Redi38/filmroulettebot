"""API keys travel in the query string, so no log line may carry a request URL."""
from __future__ import annotations

import logging

import httpx
import pytest

from app.services.tmdb import client

KEY = "secret-key-123"


def _fail_to_connect(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError(f"cannot reach {request.url}", request=request)


def _crash(request: httpx.Request) -> httpx.Response:
    raise RuntimeError(f"boom at {request.url}")


@pytest.mark.parametrize(
    "handler",
    [
        lambda request: httpx.Response(200, json={}),
        lambda request: httpx.Response(404),
        lambda request: httpx.Response(503),
        _fail_to_connect,
        _crash,
    ],
    ids=["ok", "not-found", "retried", "network", "unexpected"],
)
async def test_key_stays_out_of_the_logs(monkeypatch, caplog, handler):
    sent = []

    def record(request):
        sent.append(request.url.params["api_key"])
        return handler(request)

    async def no_sleep(_):
        pass

    monkeypatch.setattr(client, "_KEY", KEY)
    monkeypatch.setattr(client.asyncio, "sleep", no_sleep)
    monkeypatch.setattr(client, "_client", httpx.AsyncClient(transport=httpx.MockTransport(record)))
    caplog.set_level(logging.INFO)

    await client._get("/movie/1")

    assert sent and set(sent) == {KEY}
    assert KEY not in caplog.text
