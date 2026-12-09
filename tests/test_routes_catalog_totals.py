"""The catalog endpoints report how many results the filters leave in total,
not just the page count — the filter sheet's "Показать N" button reads it."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.web.server import app
from app.web.server.routes import theaters
from app.web.server.shared.constants import THEATERS_PAGE_SIZE


@pytest.fixture
def client(db_path):
    with TestClient(app) as c:
        yield c


def _movies(n: int) -> list[dict]:
    return [{"title": f"Film {i}", "release_date": "2026-12-01"} for i in range(n)]


def test_theaters_totals_cover_every_page(client, monkeypatch):
    async def now_playing(_hide):
        return _movies(THEATERS_PAGE_SIZE + 3)

    async def upcoming(_hide):
        return _movies(2)

    monkeypatch.setattr(theaters, "_get_processed_now_playing", now_playing)
    monkeypatch.setattr(theaters, "_get_processed_upcoming", upcoming)

    data = client.get("/api/theaters").json()

    assert len(data["now_playing"]) == THEATERS_PAGE_SIZE
    assert data["now_playing_total"] == THEATERS_PAGE_SIZE + 3
    assert data["upcoming_total"] == 2


def test_series_releases_total_is_counted_after_filters(client, monkeypatch):
    async def releases():
        rows = [{"title": f"Show {i}", "rating": 8.0, "airing_now": i % 2 == 0} for i in range(6)]
        return [*rows, {"title": "Low rated", "rating": 5.0, "airing_now": True}]

    monkeypatch.setattr(theaters, "get_series_releases", releases)

    assert client.get("/api/series-releases").json()["total"] == 6
    assert client.get("/api/series-releases?status=airing").json()["total"] == 3
