"""is_mid_season() / get_season_finale_dates(): the finale lookup shared by
the series-releases list and the studio showcase."""
from __future__ import annotations

import pytest

from app.services.tmdb.series import episodes


@pytest.mark.parametrize(("nxt", "expected"), [
    ({"season_number": 2, "episode_number": 1}, False),      # a premiere
    ({"season_number": 2, "episode_number": None}, False),   # unknown episode counts as the first
    ({"season_number": 2, "episode_number": 2}, True),
    ({"season_number": 2, "episode_number": 9}, True),
    ({"season_number": None, "episode_number": 5}, False),   # no season to look up
    ({"episode_number": 5}, False),
    ({}, False),
])
def test_is_mid_season(nxt, expected):
    assert episodes.is_mid_season(nxt) is expected


async def test_only_mid_season_shows_are_looked_up_and_order_is_kept(monkeypatch):
    calls = []

    async def fake_finale(tv_id, season):
        calls.append((tv_id, season))
        return f"finale-{tv_id}"

    monkeypatch.setattr(episodes, "get_season_finale_date", fake_finale)
    pairs = [
        ({"id": 1}, {"season_number": 2, "episode_number": 4}),
        ({"id": 2}, {"season_number": 1, "episode_number": 1}),
        ({"id": 3}, {"season_number": 5, "episode_number": 2}),
        ({"id": 4}, {"season_number": None, "episode_number": 3}),
    ]
    assert await episodes.get_season_finale_dates(pairs) == ["finale-1", None, "finale-3", None]
    assert sorted(calls) == [(1, 2), (3, 5)]


async def test_a_mid_season_show_with_an_unknown_finale_is_none(monkeypatch):
    async def fake_finale(tv_id, season):
        return None

    monkeypatch.setattr(episodes, "get_season_finale_date", fake_finale)
    pairs = [({"id": 1}, {"season_number": 2, "episode_number": 4})]
    assert await episodes.get_season_finale_dates(pairs) == [None]


async def test_no_pairs_means_no_lookups():
    assert await episodes.get_season_finale_dates([]) == []
