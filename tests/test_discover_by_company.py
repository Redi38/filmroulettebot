"""discover_by_company(): a studio's catalog from TMDb -> listing rows.
TMDb, the company-id lookup and the cache are stubbed."""
from __future__ import annotations

import re
from types import SimpleNamespace

import pytest

from app.services.tmdb import studios as mod
from app.services.tmdb.helpers import POSTER_ROW, poster

DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def film(movie_id, title="Film", date="2026-05-01", **extra):
    return {"id": movie_id, "title": title, "original_title": f"{title} (orig)", "release_date": date,
            "overview": "About", "vote_average": 6.66, "poster_path": f"/{movie_id}.jpg", **extra}


def tv(tv_id, name="Show", date="2026-05-01", **extra):
    return {"id": tv_id, "name": name, "original_name": f"{name} (orig)", "first_air_date": date,
            "overview": "About", "vote_average": 8.0, "poster_path": f"/{tv_id}.jpg", **extra}


@pytest.fixture
def tmdb(monkeypatch):
    s = SimpleNamespace(pages={}, calls=[], company=123, cache={}, resolve_calls=[])

    async def fake_get(path, **params):
        s.calls.append((path, params))
        return s.pages.get(params["page"])

    async def fake_resolve(name):
        s.resolve_calls.append(name)
        return s.company

    async def fake_cache_get(key, ttl):
        return s.cache.get(key)

    async def fake_cache_set(key, value):
        s.cache[key] = value

    monkeypatch.setattr(mod, "_get", fake_get)
    monkeypatch.setattr(mod, "_resolve_company_id", fake_resolve)
    monkeypatch.setattr(mod, "get_tmdb_cache", fake_cache_get)
    monkeypatch.setattr(mod, "set_tmdb_cache", fake_cache_set)
    return s


async def test_movie_row_shape(tmdb):
    tmdb.pages = {1: {"results": [film(7, "Iron")], "total_pages": 1}}
    (row,) = await mod.discover_by_company("Marvel Studios")
    assert row == {
        "id": 7, "title": "Iron", "original_title": "Iron (orig)", "release_date": "2026-05-01",
        "poster_url": poster(film(7), POSTER_ROW), "overview": "About", "rating": 6.7, "is_series": False,
    }


async def test_tv_row_reads_the_tv_field_names(tmdb):
    tmdb.pages = {1: {"results": [tv(8, "Loki")], "total_pages": 1}}
    (row,) = await mod.discover_by_company("Marvel Studios", media_type="tv")
    assert (row["title"], row["original_title"], row["release_date"]) == ("Loki", "Loki (orig)", "2026-05-01")
    assert row["is_series"] is True


async def test_undated_entries_are_dropped(tmdb):
    tmdb.pages = {1: {"results": [film(1), film(2, date=""), film(3, date=None)], "total_pages": 1}}
    rows = await mod.discover_by_company("X")
    assert [r["id"] for r in rows] == [1]


async def test_missing_optional_fields_get_defaults(tmdb):
    tmdb.pages = {1: {"results": [{"id": 1, "title": "T", "release_date": "2026-01-01"}], "total_pages": 1}}
    (row,) = await mod.discover_by_company("X")
    assert (row["original_title"], row["overview"], row["rating"]) == ("", "", "—")


async def test_windowed_movie_query(tmdb):
    tmdb.pages = {1: {"results": [], "total_pages": 1}}
    await mod.discover_by_company("X")
    ((path, params),) = tmdb.calls
    assert path == "/discover/movie"
    assert params["with_companies"] == 123 and params["page"] == 1
    assert params["sort_by"] == "primary_release_date.asc"
    assert DATE.match(params["primary_release_date.gte"])


async def test_windowed_tv_query_uses_first_air_date(tmdb):
    tmdb.pages = {1: {"results": [], "total_pages": 1}}
    await mod.discover_by_company("X", media_type="tv")
    ((path, params),) = tmdb.calls
    assert path == "/discover/tv"
    assert params["sort_by"] == "first_air_date.asc"
    assert DATE.match(params["first_air_date.gte"])


async def test_without_the_date_filter_it_walks_the_whole_catalog_by_popularity(tmdb):
    tmdb.pages = {1: {"results": [], "total_pages": 1}}
    await mod.discover_by_company("X", media_type="tv", date_filter=False)
    ((_, params),) = tmdb.calls
    assert params["sort_by"] == "popularity.desc"
    assert not any(k.endswith(".gte") for k in params)


async def test_follows_total_pages(tmdb):
    tmdb.pages = {p: {"results": [film(p)], "total_pages": 3} for p in (1, 2, 3, 4)}
    rows = await mod.discover_by_company("X")
    assert [p["page"] for _, p in tmdb.calls] == [1, 2, 3]
    assert [r["id"] for r in rows] == [1, 2, 3]


async def test_never_reads_more_than_five_pages(tmdb):
    tmdb.pages = {p: {"results": [film(p)], "total_pages": 20} for p in range(1, 21)}
    rows = await mod.discover_by_company("X")
    assert [p["page"] for _, p in tmdb.calls] == [1, 2, 3, 4, 5]
    assert len(rows) == 5


async def test_missing_total_pages_means_one_page(tmdb):
    tmdb.pages = {1: {"results": [film(1)]}, 2: {"results": [film(2)]}}
    rows = await mod.discover_by_company("X")
    assert len(tmdb.calls) == 1 and len(rows) == 1


async def test_a_failed_page_keeps_what_was_already_fetched(tmdb):
    tmdb.pages = {1: {"results": [film(1)], "total_pages": 3}, 2: None}
    rows = await mod.discover_by_company("X")
    assert [r["id"] for r in rows] == [1]
    assert len(tmdb.calls) == 2


async def test_tv_drops_talk_shows_and_kids_spinoffs(tmdb):
    tmdb.pages = {1: {"results": [
        tv(1, "Real"), tv(2, "Aftershow", genre_ids=[mod.TALK_GENRE_ID]),
        tv(3, "Toys", genre_ids=[mod.KIDS_GENRE_ID, 16]), tv(4, "Other", genre_ids=[18]),
    ], "total_pages": 1}}
    rows = await mod.discover_by_company("X", media_type="tv")
    assert [r["id"] for r in rows] == [1, 4]


async def test_movies_are_not_genre_filtered(tmdb):
    tmdb.pages = {1: {"results": [film(1, genre_ids=[mod.TALK_GENRE_ID, mod.KIDS_GENRE_ID])], "total_pages": 1}}
    assert len(await mod.discover_by_company("X")) == 1


async def test_unknown_company_gives_nothing_and_caches_nothing(tmdb):
    tmdb.company = None
    assert await mod.discover_by_company("Nobody") == []
    assert tmdb.calls == [] and tmdb.cache == {}


async def test_cached_result_short_circuits(tmdb):
    tmdb.cache["discover:movie:windowed:marvel studios"] = [{"id": 1}]
    assert await mod.discover_by_company("  Marvel Studios ") == [{"id": 1}]
    assert tmdb.calls == [] and tmdb.resolve_calls == []


@pytest.mark.parametrize(("kwargs", "key"), [
    ({}, "discover:movie:windowed:dc studios"),
    ({"media_type": "tv"}, "discover:tv:windowed:dc studios"),
    ({"media_type": "tv", "date_filter": False}, "discover:tv:all:dc studios"),
])
async def test_result_is_cached_under_a_key_per_variant_even_when_empty(tmdb, kwargs, key):
    tmdb.pages = {1: {"results": [], "total_pages": 1}}
    await mod.discover_by_company("DC Studios", **kwargs)
    assert tmdb.cache == {key: []}


class TestTmdbFailuresAreNotCached:
    """_get() returns None when TMDb is down or rate-limiting (after its
    retries). That is not "the studio has nothing": caching it would hide the
    studio's catalog for DISCOVER_CACHE_TTL (6 hours)."""

    @pytest.mark.parametrize("failed_response", [None, {}])
    async def test_a_failure_on_the_first_page_is_returned_but_not_cached(self, tmdb, failed_response):
        tmdb.pages = {1: failed_response}
        assert await mod.discover_by_company("X") == []
        assert tmdb.cache == {}

    async def test_a_failure_part_way_keeps_the_rows_but_does_not_cache_a_truncated_catalog(self, tmdb):
        tmdb.pages = {1: {"results": [film(1)], "total_pages": 3}, 2: None}
        rows = await mod.discover_by_company("X")
        assert [r["id"] for r in rows] == [1]
        assert tmdb.cache == {}

    async def test_the_next_request_after_a_failure_retries_and_caches(self, tmdb):
        tmdb.pages = {1: None}
        assert await mod.discover_by_company("X") == []

        tmdb.pages = {1: {"results": [film(1)], "total_pages": 1}}
        rows = await mod.discover_by_company("X")
        assert [r["id"] for r in rows] == [1]
        assert list(tmdb.cache.values()) == [rows]

    async def test_a_failure_while_tv_is_filtered_is_not_cached_either(self, tmdb):
        tmdb.pages = {1: {"results": [tv(1)], "total_pages": 2}, 2: None}
        rows = await mod.discover_by_company("X", media_type="tv")
        assert [r["id"] for r in rows] == [1]
        assert tmdb.cache == {}

    async def test_a_genuinely_empty_catalog_is_still_cached(self, tmdb):
        tmdb.pages = {1: {"results": [], "total_pages": 1}}
        assert await mod.discover_by_company("X") == []
        assert list(tmdb.cache.values()) == [[]]

    async def test_stopping_at_the_page_cap_is_not_a_failure_and_is_cached(self, tmdb):
        tmdb.pages = {p: {"results": [film(p)], "total_pages": 20} for p in range(1, 21)}
        rows = await mod.discover_by_company("X")
        assert len(rows) == mod.MAX_DISCOVER_PAGES
        assert list(tmdb.cache.values()) == [rows]
