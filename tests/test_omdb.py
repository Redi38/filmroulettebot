from __future__ import annotations

import httpx
import pytest

from app.config import settings
from app.services import omdb
from app.services.tmdb.helpers import imdb_id


@pytest.fixture
def omdb_api(initialized_db, monkeypatch):
    """Route OMDb calls to a fake transport; returns (calls, reply)."""
    from app.db.database import clear_mem_cache

    clear_mem_cache()
    omdb._failures.clear()
    calls: list[httpx.Request] = []
    reply = {"status": 200, "json": {"Ratings": [{"Source": "Rotten Tomatoes", "Value": "91%"}]}}

    def handler(request):
        calls.append(request)
        return httpx.Response(reply["status"], json=reply["json"])

    monkeypatch.setattr(settings, "OMDB_API_KEY", "secret-key")
    monkeypatch.setattr(omdb, "_client", httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return calls, reply


async def test_score_is_fetched_once_then_cached(omdb_api):
    calls, _ = omdb_api
    assert await omdb.get_rt_rating("tt1") == "91%"
    assert await omdb.get_rt_rating("tt1") == "91%"
    assert len(calls) == 1


async def test_missing_score_is_cached_too(omdb_api):
    calls, reply = omdb_api
    reply["json"] = {"Response": "True", "Ratings": []}
    assert await omdb.get_rt_rating("tt2") is None
    assert await omdb.get_rt_rating("tt2") is None
    assert len(calls) == 1


async def test_failure_returns_none_without_logging_the_key(omdb_api, caplog):
    calls, reply = omdb_api
    reply["status"] = 401
    caplog.set_level("WARNING", logger=omdb.__name__)
    assert await omdb.get_rt_rating("tt3") is None
    assert await omdb.get_rt_rating("tt3") is None
    assert len(calls) == 1
    assert "secret-key" not in "".join(r.getMessage() for r in caplog.records if r.name == omdb.__name__)


async def test_disabled_without_key(omdb_api, monkeypatch):
    calls, _ = omdb_api
    monkeypatch.setattr(settings, "OMDB_API_KEY", "")
    assert await omdb.get_rt_rating("tt4") is None
    assert not calls


def test_imdb_id_from_movie_and_tv_details():
    assert imdb_id({"imdb_id": "tt1"}) == "tt1"
    assert imdb_id({"external_ids": {"imdb_id": "tt2"}}) == "tt2"
    assert imdb_id({}) is None
