"""/api/showcase/{studio}: how the studio's movie and TV catalogs are merged,
deduplicated, split into upcoming/released and turned into "new seasons".
TMDb discovery and the user's list are stubbed."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.usefixtures("db_path")


def day(offset):
    return (datetime.now(UTC) + timedelta(days=offset)).strftime("%Y-%m-%d")


def row(rid, title, date, original=None, is_series=False):
    return {"id": rid, "title": title, "original_title": original if original is not None else title,
            "release_date": date, "poster_url": None, "overview": "", "rating": 7.0, "is_series": is_series}


def titles(items):
    return [m["title"] for m in items]


@pytest.fixture
def tmdb(monkeypatch):
    from app.services.tmdb.series import episodes
    from app.web.server.routes import showcase as mod

    s = SimpleNamespace(movies=[], tv=[], tv_all=[], own=[], next_eps={}, finales={},
                        discover_calls=[], next_calls=[], finale_calls=[])

    async def fake_discover(name, media_type="movie", date_filter=True):
        s.discover_calls.append((name, media_type, date_filter))
        source = s.movies if media_type == "movie" else (s.tv if date_filter else s.tv_all)
        return [dict(m) for m in source]

    async def fake_next(tv_id):
        s.next_calls.append(tv_id)
        return s.next_eps.get(tv_id)

    async def fake_finale(tv_id, season):
        s.finale_calls.append((tv_id, season))
        return s.finales.get((tv_id, season))

    async def fake_items(category):
        return list(s.own)

    monkeypatch.setattr(mod, "discover_by_company", fake_discover)
    monkeypatch.setattr(mod, "get_tv_next_episode", fake_next)
    # The finale lookup is shared with the releases list and lives in episodes.py.
    monkeypatch.setattr(episodes, "get_season_finale_date", fake_finale)
    monkeypatch.setattr(mod, "get_items", fake_items)
    return s


@pytest.fixture
def get(tmdb):
    from app.web.server import app

    with TestClient(app) as client:
        yield lambda studio="marvel": client.get(f"/api/showcase/{studio}")


def nxt(season=2, episode=1, air_date="2027-02-01"):
    return {"season_number": season, "episode_number": episode, "air_date": air_date}


class TestEndpoint:
    def test_unknown_studio_is_404(self, get):
        assert get("pixar").status_code == 404

    def test_response_is_not_browser_cached(self, get):
        assert get().headers["cache-control"] == "private, no-cache"

    def test_all_three_discover_variants_are_requested_for_every_studio_name(self, get, tmdb, monkeypatch):
        from app.web.server.routes import showcase as mod

        monkeypatch.setitem(mod.STUDIO_QUERIES, "marvel", ("Studio A", "Studio B"))
        get()
        assert sorted(tmdb.discover_calls) == sorted(
            (n, mt, df) for n in ("Studio A", "Studio B")
            for mt, df in (("movie", True), ("tv", True), ("tv", False))
        )

    def test_empty_catalogs(self, get):
        assert get().json() == {"upcoming": [], "released": [], "new_seasons": []}


class TestUpcomingReleasedSplit:
    def test_split_at_today_and_sorted(self, get, tmdb):
        tmdb.movies = [
            row(1, "Past Old", day(-300)), row(2, "Past New", day(-10)),
            row(3, "Today", day(0)), row(4, "Soon", day(5)), row(5, "Later", day(90)),
        ]
        data = get().json()
        assert titles(data["upcoming"]) == ["Today", "Soon", "Later"]   # soonest first
        assert titles(data["released"]) == ["Past New", "Past Old"]     # newest first


class TestDeduplication:
    def test_same_title_is_listed_once_even_across_studio_names(self, get, tmdb, monkeypatch):
        from app.web.server.routes import showcase as mod

        monkeypatch.setitem(mod.STUDIO_QUERIES, "marvel", ("A", "B"))  # the stub returns the same list for both
        tmdb.movies = [row(1, "Iron Film", day(-5))]
        assert titles(get().json()["released"]) == ["Iron Film"]

    def test_title_match_ignores_case_and_spaces(self, get, tmdb):
        tmdb.movies = [row(1, "Iron Film", day(-5)), row(2, " IRON FILM ", day(-4))]
        assert titles(get().json()["released"]) == ["Iron Film"]

    def test_a_title_equal_to_an_earlier_items_original_title_is_dropped(self, get, tmdb):
        # The same film listed under its localised and its original name.
        tmdb.movies = [row(1, "Железный человек", day(-5), original="Iron Man"),
                       row(2, "iron man", day(-6), original="")]
        assert titles(get().json()["released"]) == ["Железный человек"]

    def test_a_different_title_with_the_same_original_title_is_kept(self, get, tmdb):
        tmdb.movies = [row(1, "Железный человек", day(-5), original="Iron Man"),
                       row(2, "Iron Man (dub)", day(-6), original="Iron Man")]
        assert titles(get().json()["released"]) == ["Железный человек", "Iron Man (dub)"]

    def test_a_movie_that_is_really_a_tv_show_is_dropped(self, get, tmdb):
        tmdb.tv = [row(10, "Локи", day(-20), original="Loki", is_series=True)]
        tmdb.movies = [row(11, "Loki: the movie cut", day(-30), original="Loki")]
        data = get().json()
        assert titles(data["released"]) == ["Локи"]

    def test_tv_shows_are_listed_alongside_movies(self, get, tmdb):
        tmdb.tv = [row(10, "Show", day(-20), is_series=True)]
        tmdb.movies = [row(11, "Film", day(-30))]
        assert titles(get().json()["released"]) == ["Show", "Film"]

    def test_blocklisted_and_untitled_entries_are_removed(self, get, tmdb):
        tmdb.movies = [row(1, "LEGO Marvel Special", day(-5)), row(2, "", day(-5), original=""),
                       row(3, "Real Film", day(-5))]
        assert titles(get().json()["released"]) == ["Real Film"]

    def test_in_list_flags_follow_the_users_list(self, get, tmdb):
        tmdb.own = ["real film"]
        tmdb.movies = [row(1, "Real Film", day(-5)), row(2, "Other", day(-6))]
        flags = {m["title"]: m["in_list"] for m in get().json()["released"]}
        assert flags == {"Real Film": True, "Other": False}


class TestNewSeasons:
    def test_a_show_with_a_next_season_is_listed_with_its_episode(self, get, tmdb):
        tmdb.tv_all = [row(10, "Loki", day(-400), is_series=True)]
        tmdb.next_eps = {10: nxt(season=2, episode=1, air_date="2027-02-01")}
        (entry,) = get().json()["new_seasons"]
        assert entry["title"] == "Loki"
        assert entry["next_season"] == nxt(season=2, episode=1, air_date="2027-02-01")
        assert entry["airing_now"] is False
        assert "season_finale_date" not in entry
        assert tmdb.finale_calls == []

    def test_a_show_mid_season_gets_its_finale_date(self, get, tmdb):
        tmdb.tv_all = [row(10, "Loki", day(-400), is_series=True)]
        tmdb.next_eps = {10: nxt(season=2, episode=4, air_date="2027-02-01")}
        tmdb.finales = {(10, 2): "2027-03-15"}
        (entry,) = get().json()["new_seasons"]
        assert entry["airing_now"] is True
        assert entry["season_finale_date"] == "2027-03-15"
        assert tmdb.finale_calls == [(10, 2)]

    def test_mid_season_with_no_known_finale_is_not_airing_now(self, get, tmdb):
        tmdb.tv_all = [row(10, "Loki", day(-400), is_series=True)]
        tmdb.next_eps = {10: nxt(season=2, episode=4)}
        (entry,) = get().json()["new_seasons"]
        assert entry["airing_now"] is False
        assert "season_finale_date" not in entry

    def test_shows_without_a_scheduled_episode_or_an_id_are_skipped(self, get, tmdb):
        tmdb.tv_all = [row(10, "Has Next", day(-400), is_series=True),
                       row(11, "No Next", day(-400), is_series=True),
                       {**row(0, "No Id", day(-400), is_series=True), "id": None}]
        tmdb.next_eps = {10: nxt(), 11: None}
        assert titles(get().json()["new_seasons"]) == ["Has Next"]
        assert 0 not in tmdb.next_calls and None not in tmdb.next_calls

    def test_junk_and_repeated_titles_are_not_tracked(self, get, tmdb):
        tmdb.tv_all = [row(10, "Loki", day(-400), is_series=True),
                       row(11, "LOKI", day(-300), is_series=True),
                       row(12, "Hot Wheels Show", day(-300), is_series=True)]
        tmdb.next_eps = {10: nxt(), 11: nxt(), 12: nxt()}
        assert titles(get().json()["new_seasons"]) == ["Loki"]
        assert sorted(tmdb.next_calls) == [10]

    def test_only_the_whole_catalog_list_is_tracked(self, get, tmdb):
        tmdb.tv = [row(10, "Windowed Only", day(-20), is_series=True)]
        tmdb.next_eps = {10: nxt()}
        data = get().json()
        assert data["new_seasons"] == []
        assert titles(data["released"]) == ["Windowed Only"]  # still shown as a release

    def test_sorted_by_next_air_date_and_flagged_in_list(self, get, tmdb):
        tmdb.own = ["B show"]
        tmdb.tv_all = [row(1, "A Show", day(-400), is_series=True), row(2, "B Show", day(-400), is_series=True),
                       row(3, "C Show", day(-400), is_series=True)]
        tmdb.next_eps = {1: nxt(air_date="2027-03-01"), 2: nxt(air_date="2027-01-01"), 3: nxt(air_date="2027-02-01")}
        entries = get().json()["new_seasons"]
        assert titles(entries) == ["B Show", "C Show", "A Show"]
        assert {e["title"]: e["in_list"] for e in entries} == {"A Show": False, "B Show": True, "C Show": False}


class TestPureHelpers:
    """The merge/split/track steps work on plain lists, so no TMDb stubbing."""

    def test_merge_puts_tv_first_and_each_title_once(self):
        from app.web.server.routes.showcase import _merge_catalog

        tv = [row(1, "Show", "2026-01-01", is_series=True)]
        movies = [row(2, "Film", "2026-02-01"), row(3, "SHOW", "2026-03-01")]
        merged = _merge_catalog([movies], [tv], [])
        assert titles(merged) == ["Show", "Film"]

    def test_merge_uses_the_whole_tv_catalog_to_spot_tv_shows_posing_as_movies(self):
        from app.web.server.routes.showcase import _merge_catalog

        old_show = row(1, "Старый сериал", "2015-01-01", original="Old Show", is_series=True)
        movie = row(2, "Another", "2026-01-01", original="Old Show")
        assert titles(_merge_catalog([[movie]], [], [[old_show]])) == []

    def test_split_puts_today_in_upcoming(self):
        from app.web.server.routes.showcase import _split_by_release

        items = [row(1, "A", "2026-12-12"), row(2, "B", "2026-12-13"), row(3, "C", "2026-12-14")]
        upcoming, released = _split_by_release(items, "2026-12-13")
        assert (titles(upcoming), titles(released)) == (["B", "C"], ["A"])

    def test_tracked_shows_keeps_the_first_of_a_repeated_title_and_needs_an_id(self):
        from app.web.server.routes.showcase import _tracked_shows

        first = row(1, "Loki", "2021-01-01", is_series=True)
        again = row(2, "loki", "2022-01-01", is_series=True)
        no_id = {**row(0, "Idless", "2022-01-01", is_series=True), "id": None}
        assert _tracked_shows([[first, no_id], [again]]) == [first]
