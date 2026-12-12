"""Per-user state layered over the global TMDb discovery tabs: the `in_list`
flag, the skipped-titles filter and the `added=hide|only` filter on
/api/theaters, /api/series-releases and /api/showcase/{studio}.

test_discovery_filters.py stubs all user data to empty, so none of this was
covered there. TMDb is stubbed with fixed listings and the user's lists are
supplied per test via the `user_data` fixture.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.usefixtures("db_path")


def movie(title, date="2026-09-01", rating=8.0, **extra):
    return {
        "id": abs(hash(title)) % 100000,
        "title": title,
        "original_title": title,
        "release_date": date,
        "poster_url": None,
        "overview": "",
        "rating": rating,
        "is_series": False,
        **extra,
    }


def titles(items):
    return [m["title"] for m in items]


@pytest.fixture
def user_data():
    """Mutable stand-in for the user's DB state; tests fill it in."""
    return {"items": {}, "skipped": {}, "upcoming": []}


@pytest.fixture
def stub_user_data(monkeypatch, user_data):
    from app.web.server.routes import showcase as showcase_module
    from app.web.server.routes import theaters as theaters_module

    async def get_items(category):
        return list(user_data["items"].get(category, []))

    async def get_skipped(scope):
        return list(user_data["skipped"].get(scope, []))

    async def get_upcoming_movies():
        return list(user_data["upcoming"])

    async def no_setting(*args, **kwargs):
        return False

    monkeypatch.setattr(theaters_module, "get_items", get_items)
    monkeypatch.setattr(theaters_module, "get_skipped", get_skipped)
    monkeypatch.setattr(theaters_module, "get_upcoming_movies", get_upcoming_movies)
    monkeypatch.setattr(theaters_module, "get_bool_setting", no_setting)
    monkeypatch.setattr(showcase_module, "get_items", get_items)


@pytest.fixture
def theaters_client(monkeypatch, stub_user_data):
    from app.web.server.routes import theaters as theaters_module

    now_playing = [movie("Alpha"), movie("Beta"), movie("Gamma")]
    upcoming = [movie("Alpha"), movie("Delta"), movie("Epsilon")]

    async def fake_now(hide_local_only):
        return [dict(m) for m in now_playing]

    async def fake_upcoming(hide_local_only):
        return [dict(m) for m in upcoming]

    monkeypatch.setattr(theaters_module, "_get_processed_now_playing", fake_now)
    monkeypatch.setattr(theaters_module, "_get_processed_upcoming", fake_upcoming)

    from app.web.server import app

    with TestClient(app) as client:
        yield client


@pytest.fixture
def series_client(monkeypatch, stub_user_data):
    from app.web.server.routes import theaters as theaters_module

    releases = [
        {**movie("Show A"), "is_series": True},
        {**movie("Show B"), "is_series": True},
        {**movie("Show C"), "is_series": True},
    ]

    async def fake_releases():
        return [dict(m) for m in releases]

    monkeypatch.setattr(theaters_module, "get_series_releases", fake_releases)

    from app.web.server import app

    with TestClient(app) as client:
        yield client


def in_list(items):
    return {m["title"]: m["in_list"] for m in items}


class TestTheatersInList:
    def test_nothing_owned_means_nothing_flagged(self, theaters_client):
        data = theaters_client.get("/api/theaters").json()
        assert in_list(data["now_playing"]) == {"Alpha": False, "Beta": False, "Gamma": False}
        assert in_list(data["upcoming"]) == {"Alpha": False, "Delta": False, "Epsilon": False}

    def test_now_playing_checks_movies_and_cartoons(self, theaters_client, user_data):
        user_data["items"] = {"movies": ["Alpha"], "cartoons": ["Gamma"], "series": ["Beta"]}
        data = theaters_client.get("/api/theaters").json()
        assert in_list(data["now_playing"]) == {"Alpha": True, "Beta": False, "Gamma": True}

    def test_upcoming_checks_only_the_upcoming_list(self, theaters_client, user_data):
        # "Alpha" is owned as a movie but only "Delta" is on the upcoming list.
        user_data["items"] = {"movies": ["Alpha"]}
        user_data["upcoming"] = ["Delta"]
        data = theaters_client.get("/api/theaters").json()
        assert in_list(data["upcoming"]) == {"Alpha": False, "Delta": True, "Epsilon": False}

    def test_matching_ignores_case(self, theaters_client, user_data):
        user_data["items"] = {"movies": ["aLpHa"]}
        data = theaters_client.get("/api/theaters").json()
        assert in_list(data["now_playing"])["Alpha"] is True


class TestTheatersSkipped:
    def test_skipped_title_is_hidden_from_its_own_column_only(self, theaters_client, user_data):
        user_data["skipped"] = {"theaters_now_playing": ["Alpha"]}
        data = theaters_client.get("/api/theaters").json()
        assert titles(data["now_playing"]) == ["Beta", "Gamma"]
        assert titles(data["upcoming"]) == ["Alpha", "Delta", "Epsilon"]

    def test_upcoming_scope_hides_from_upcoming_only(self, theaters_client, user_data):
        user_data["skipped"] = {"theaters_upcoming": ["Alpha"]}
        data = theaters_client.get("/api/theaters").json()
        assert titles(data["now_playing"]) == ["Alpha", "Beta", "Gamma"]
        assert titles(data["upcoming"]) == ["Delta", "Epsilon"]

    def test_skip_matching_ignores_case(self, theaters_client, user_data):
        user_data["skipped"] = {"theaters_now_playing": ["BETA"]}
        data = theaters_client.get("/api/theaters").json()
        assert titles(data["now_playing"]) == ["Alpha", "Gamma"]

    def test_totals_describe_the_filtered_list(self, theaters_client, user_data):
        user_data["skipped"] = {"theaters_now_playing": ["Alpha", "Beta"]}
        data = theaters_client.get("/api/theaters").json()
        assert data["now_playing_total"] == 1


class TestTheatersAddedFilter:
    @pytest.fixture(autouse=True)
    def _owned(self, user_data):
        user_data["items"] = {"movies": ["Alpha"]}
        user_data["upcoming"] = ["Delta"]

    def test_hide_drops_owned_titles_from_both_columns(self, theaters_client):
        data = theaters_client.get("/api/theaters?added=hide").json()
        assert titles(data["now_playing"]) == ["Beta", "Gamma"]
        assert titles(data["upcoming"]) == ["Alpha", "Epsilon"]

    def test_only_keeps_owned_titles_in_both_columns(self, theaters_client):
        data = theaters_client.get("/api/theaters?added=only").json()
        assert titles(data["now_playing"]) == ["Alpha"]
        assert titles(data["upcoming"]) == ["Delta"]

    def test_all_keeps_everything(self, theaters_client):
        data = theaters_client.get("/api/theaters?added=all").json()
        assert len(data["now_playing"]) == 3
        assert len(data["upcoming"]) == 3

    def test_unrecognised_value_behaves_like_all(self, theaters_client):
        data = theaters_client.get("/api/theaters?added=whatever").json()
        assert len(data["now_playing"]) == 3
        assert len(data["upcoming"]) == 3

    def test_totals_describe_the_filtered_list(self, theaters_client):
        data = theaters_client.get("/api/theaters?added=hide").json()
        assert data["now_playing_total"] == 2
        assert data["upcoming_total"] == 2


class TestSeriesUserState:
    def test_in_list_uses_the_series_list(self, series_client, user_data):
        user_data["items"] = {"series": ["Show B"], "movies": ["Show A"]}
        data = series_client.get("/api/series-releases").json()
        assert in_list(data["releases"]) == {"Show A": False, "Show B": True, "Show C": False}

    def test_in_list_ignores_case(self, series_client, user_data):
        user_data["items"] = {"series": ["show b"]}
        data = series_client.get("/api/series-releases").json()
        assert in_list(data["releases"])["Show B"] is True

    def test_skipped_titles_are_hidden(self, series_client, user_data):
        user_data["skipped"] = {"series_releases": ["Show A", "SHOW C"]}
        data = series_client.get("/api/series-releases").json()
        assert titles(data["releases"]) == ["Show B"]
        assert data["total"] == 1

    def test_other_scopes_do_not_hide_series(self, series_client, user_data):
        user_data["skipped"] = {"theaters_now_playing": ["Show A"]}
        data = series_client.get("/api/series-releases").json()
        assert len(data["releases"]) == 3

    def test_added_hide(self, series_client, user_data):
        user_data["items"] = {"series": ["Show B"]}
        data = series_client.get("/api/series-releases?added=hide").json()
        assert titles(data["releases"]) == ["Show A", "Show C"]

    def test_added_only(self, series_client, user_data):
        user_data["items"] = {"series": ["Show B"]}
        data = series_client.get("/api/series-releases?added=only").json()
        assert titles(data["releases"]) == ["Show B"]


class TestShowcaseInList:
    @pytest.fixture
    def showcase_client(self, monkeypatch, stub_user_data):
        from app.web.server.routes import showcase as showcase_module

        films = [
            movie("Iron Film", "2000-05-01"),
            movie("Thor Film", "2000-06-01"),
            movie("Future Film", "2999-01-01"),
        ]

        async def fake_discover(name, media_type="movie", date_filter=True):
            return [dict(m) for m in films] if media_type == "movie" else []

        monkeypatch.setattr(showcase_module, "discover_by_company", fake_discover)

        from app.web.server import app

        with TestClient(app) as client:
            yield client

    def test_in_list_flag_uses_the_studio_list(self, showcase_client, user_data):
        user_data["items"] = {"marvel": ["thor film"], "dc": ["Iron Film"]}
        data = showcase_client.get("/api/showcase/marvel").json()
        flags = {**in_list(data["released"]), **in_list(data["upcoming"])}
        assert flags == {"Iron Film": False, "Thor Film": True, "Future Film": False}

    def test_splits_released_and_upcoming(self, showcase_client):
        data = showcase_client.get("/api/showcase/marvel").json()
        assert titles(data["upcoming"]) == ["Future Film"]
        assert titles(data["released"]) == ["Thor Film", "Iron Film"]  # newest first
