"""get_series_releases(): TMDb discovery -> one row per show with an
upcoming episode. TMDb and the cache are stubbed; the tests pin the row
shape, the exclusion rules, ordering, paging and caching."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.tmdb.helpers import POSTER_ROW, poster
from app.services.tmdb.series import episodes
from app.services.tmdb.series import releases as mod


def show(tv_id, name="Show", **extra):
    return {"id": tv_id, "name": name, "original_name": f"{name} (orig)", "overview": "About",
            "vote_average": 7.84, "poster_path": f"/{tv_id}.jpg", **extra}


def nxt(season=1, episode=1, air_date="2026-12-20", episodes=10):
    return {"season_number": season, "episode_number": episode, "air_date": air_date,
            "number_of_episodes": episodes}


@pytest.fixture
def tmdb(monkeypatch):
    s = SimpleNamespace(pages={}, discover_calls=[], next_eps={}, next_calls=[], finales={},
                        finale_calls=[], cache={}, cache_reads=[])

    async def fake_get(path, **params):
        s.discover_calls.append((path, params))
        return s.pages.get(params["page"])

    async def fake_next(tv_id):
        s.next_calls.append(tv_id)
        return s.next_eps.get(tv_id)

    async def fake_finale(tv_id, season):
        s.finale_calls.append((tv_id, season))
        return s.finales.get((tv_id, season))

    async def fake_cache_get(key, ttl):
        s.cache_reads.append(key)
        return s.cache.get(key)

    async def fake_cache_set(key, value):
        s.cache[key] = value

    monkeypatch.setattr(mod, "_get", fake_get)
    monkeypatch.setattr(mod, "get_tv_next_episode", fake_next)
    # The finale lookup is shared with the showcase and lives in episodes.py.
    monkeypatch.setattr(episodes, "get_season_finale_date", fake_finale)
    monkeypatch.setattr(mod, "get_tmdb_cache", fake_cache_get)
    monkeypatch.setattr(mod, "set_tmdb_cache", fake_cache_set)
    return s


async def test_row_shape_for_a_debuting_series(tmdb):
    tmdb.pages = {1: {"results": [show(1, "Debut")], "total_pages": 1}}
    tmdb.next_eps = {1: nxt(season=1, episode=1, air_date="2026-12-20")}
    (row,) = await mod.get_series_releases()
    assert row == {
        "id": 1, "title": "Debut", "original_title": "Debut (orig)",
        "release_date": "2026-12-20", "poster_url": poster(show(1), POSTER_ROW),
        "overview": "About", "rating": 7.8, "is_series": True, "season_number": 1,
        "is_new_season": False, "is_new_series": True, "airing_now": False,
    }


async def test_new_season_of_a_returning_show(tmdb):
    tmdb.pages = {1: {"results": [show(1)], "total_pages": 1}}
    tmdb.next_eps = {1: nxt(season=3, episode=1)}
    (row,) = await mod.get_series_releases()
    assert (row["is_new_season"], row["is_new_series"], row["airing_now"]) == (True, False, False)
    assert row["season_number"] == 3
    assert tmdb.finale_calls == []  # episode 1: nothing mid-release to look up


async def test_mid_season_show_uses_the_finale_date(tmdb):
    tmdb.pages = {1: {"results": [show(1)], "total_pages": 1}}
    tmdb.next_eps = {1: nxt(season=2, episode=4, air_date="2026-12-20")}
    tmdb.finales = {(1, 2): "2027-01-30"}
    (row,) = await mod.get_series_releases()
    assert row["airing_now"] is True
    assert row["release_date"] == "2027-01-30"
    assert (row["is_new_season"], row["is_new_series"]) == (False, False)
    assert tmdb.finale_calls == [(1, 2)]


async def test_mid_season_without_a_known_finale_is_not_airing_now(tmdb):
    tmdb.pages = {1: {"results": [show(1)], "total_pages": 1}}
    tmdb.next_eps = {1: nxt(season=2, episode=4, air_date="2026-12-20")}
    (row,) = await mod.get_series_releases()
    assert row["airing_now"] is False
    assert row["release_date"] == "2026-12-20"


async def test_missing_fields_get_defaults(tmdb):
    tmdb.pages = {1: {"results": [{"id": 1}], "total_pages": 1}}
    tmdb.next_eps = {1: {"season_number": None, "episode_number": None, "air_date": "2026-12-20"}}
    (row,) = await mod.get_series_releases()
    assert (row["title"], row["original_title"], row["overview"]) == ("", "", "")
    assert row["rating"] == "—"
    assert row["season_number"] == 1
    assert row["is_new_series"] is True


async def test_zero_rating_is_a_dash(tmdb):
    tmdb.pages = {1: {"results": [show(1, vote_average=0)], "total_pages": 1}}
    tmdb.next_eps = {1: nxt()}
    (row,) = await mod.get_series_releases()
    assert row["rating"] == "—"


async def test_shows_without_a_scheduled_episode_are_left_out(tmdb):
    tmdb.pages = {1: {"results": [show(1), show(2), show(3)], "total_pages": 1}}
    tmdb.next_eps = {1: nxt(), 2: None, 3: {"season_number": 1, "episode_number": 1, "air_date": None}}
    rows = await mod.get_series_releases()
    assert [r["id"] for r in rows] == [1]


async def test_long_running_shows_are_left_out(tmdb):
    tmdb.pages = {1: {"results": [show(1), show(2), show(3), show(4)], "total_pages": 1}}
    tmdb.next_eps = {
        1: nxt(episodes=mod.MAX_SERIES_EPISODES + 1),   # soap: out
        2: nxt(episodes=mod.MAX_SERIES_EPISODES),       # exactly at the limit: kept
        3: nxt(episodes=None),                          # unknown count: kept
        4: nxt(episodes="lots"),                        # not an int: kept
    }
    rows = await mod.get_series_releases()
    assert sorted(r["id"] for r in rows) == [2, 3, 4]


async def test_duplicate_and_id_less_results_are_collapsed(tmdb):
    tmdb.pages = {
        1: {"results": [show(1), {"name": "no id"}, show(2)], "total_pages": 2},
        2: {"results": [show(1, "Dup"), show(3)], "total_pages": 2},
    }
    tmdb.next_eps = {1: nxt(), 2: nxt(), 3: nxt()}
    rows = await mod.get_series_releases()
    assert sorted(r["id"] for r in rows) == [1, 2, 3]
    assert sorted(tmdb.next_calls) == [1, 2, 3]  # one lookup per distinct show
    assert next(r for r in rows if r["id"] == 1)["title"] == "Show"  # first occurrence wins


async def test_rows_are_sorted_by_release_date(tmdb):
    tmdb.pages = {1: {"results": [show(1), show(2), show(3)], "total_pages": 1}}
    tmdb.next_eps = {1: nxt(air_date="2027-01-10"), 2: nxt(air_date="2026-12-15"), 3: nxt(air_date="2026-12-30")}
    rows = await mod.get_series_releases()
    assert [r["id"] for r in rows] == [2, 3, 1]


async def test_discover_request_shape(tmdb):
    tmdb.pages = {1: {"results": [], "total_pages": 1}}
    await mod.get_series_releases(region="PL")
    ((path, params),) = tmdb.discover_calls
    assert path == "/discover/tv"
    assert params["watch_region"] == "PL"
    assert params["sort_by"] == "popularity.desc"
    assert params["page"] == 1
    assert params["air_date.gte"] < params["air_date.lte"]
    assert len(params["air_date.gte"]) == len("2026-12-13")


async def test_paging_stops_at_total_pages(tmdb):
    tmdb.pages = {p: {"results": [show(p)], "total_pages": 2} for p in (1, 2, 3)}
    tmdb.next_eps = {p: nxt() for p in (1, 2, 3)}
    rows = await mod.get_series_releases(pages=3)
    assert [p["page"] for _, p in tmdb.discover_calls] == [1, 2]
    assert len(rows) == 2


async def test_paging_is_capped_by_the_pages_argument(tmdb):
    tmdb.pages = {p: {"results": [show(p)], "total_pages": 9} for p in range(1, 10)}
    tmdb.next_eps = {p: nxt() for p in range(1, 10)}
    await mod.get_series_releases(pages=2)
    assert [p["page"] for _, p in tmdb.discover_calls] == [1, 2]


@pytest.mark.parametrize("first_page", [None, {}, {"results": []}])
async def test_an_empty_first_page_ends_the_search(tmdb, first_page):
    tmdb.pages = {1: first_page}
    assert await mod.get_series_releases() == []
    assert len(tmdb.discover_calls) == 1


async def test_a_cached_result_is_returned_without_touching_tmdb(tmdb):
    tmdb.cache["series_releases:UA"] = [{"id": 99}]
    assert await mod.get_series_releases() == [{"id": 99}]
    assert tmdb.discover_calls == [] and tmdb.next_calls == []


async def test_the_result_is_cached_per_region_even_when_empty(tmdb):
    tmdb.pages = {1: {"results": []}}
    await mod.get_series_releases(region="PL")
    assert tmdb.cache == {"series_releases:PL": []}
