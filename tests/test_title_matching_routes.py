"""Case-insensitive title matching where the web list search and the bot's
upcoming-check message compare titles."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.db.database import add_item

pytestmark = pytest.mark.usefixtures("db_path")


@pytest.fixture
def client(initialized_db, monkeypatch):
    # Listing a page schedules a TMDb poster lookup for every title it has
    # no cached poster for; these tests are about the search, not TMDb.
    monkeypatch.setattr("app.web.server.routes.items.schedule_poster_backfill", lambda *a, **k: None)
    from app.web.server import app

    with TestClient(app) as c:
        yield c


async def test_list_search_ignores_case_and_surrounding_spaces(client):
    await add_item("movies", "Матрица")
    await add_item("movies", "Начало")
    data = client.get("/api/movies/items", params={"q": "  МАТР "}).json()
    assert [i["title"] for i in data["items"]] == ["Матрица"]
    assert data["total_count"] == 1


async def test_list_search_uses_the_same_folding_as_the_database(client):
    await add_item("movies", "Straße")
    data = client.get("/api/movies/items", params={"q": "STRASSE"}).json()
    assert [i["title"] for i in data["items"]] == ["Straße"]


async def test_blank_search_returns_everything(client):
    await add_item("movies", "A")
    await add_item("movies", "B")
    data = client.get("/api/movies/items", params={"q": "   "}).json()
    assert data["total_count"] == 2


@pytest.mark.parametrize("title", ["Straße", "  Матрица ", "MATRIX", "Ὀδυσσεύς"])
def test_movie_info_cache_key_is_the_same_everywhere_it_is_built(title):
    """random_filters reads rows that posters/media_info wrote, so the three
    key builders must agree for every spelling of a title."""
    from app.web.server.shared import posters, random_filters

    assert random_filters._cache_key(title) == posters._cache_key(random_filters._MOVIE_INFO, title)
    assert random_filters._cache_key(title) == random_filters._cache_key(f"  {title.upper()} ")
