"""Global "series releases soon" discovery — new seasons of returning
shows and freshly debuting series alike, independent of the user's own
tracked list (see tracked.py for that)."""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

from app.db.database import get_tmdb_cache, set_tmdb_cache

from ..cache_ttl import DISCOVER_CACHE_TTL
from ..client import _get
from ..helpers import POSTER_ROW, poster
from .episodes import get_season_finale_dates, get_tv_next_episode

MAX_SERIES_EPISODES = 100
RELEASE_WINDOW_DAYS = 45


async def _discover_airing_shows(region: str, pages: int) -> list[dict[str, Any]]:
    """Popular shows with an episode airing in the next RELEASE_WINDOW_DAYS,
    read page by page until `pages`, the last page, or an empty/failed page."""
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    horizon = (datetime.now(UTC) + timedelta(days=RELEASE_WINDOW_DAYS)).strftime("%Y-%m-%d")
    raw: list[dict[str, Any]] = []
    for page in range(1, pages + 1):
        data = await _get(
            "/discover/tv",
            **{
                "air_date.gte": today,
                "air_date.lte": horizon,
                "sort_by": "popularity.desc",
                "page": page,
                "watch_region": region,
            },
        )
        if not data or not data.get("results"):
            break
        raw.extend(data["results"])
        if page >= (data.get("total_pages") or 1):
            break
    return raw


def _unique_by_id(shows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """First occurrence of each show id; results without an id are dropped."""
    seen: set[int] = set()
    unique = []
    for show in shows:
        tv_id = show.get("id")
        if not tv_id or tv_id in seen:
            continue
        seen.add(tv_id)
        unique.append(show)
    return unique


def _is_long_running(next_episode: dict[str, Any]) -> bool:
    count = next_episode.get("number_of_episodes")
    return isinstance(count, int) and count > MAX_SERIES_EPISODES


def _release_row(show: dict[str, Any], nxt: dict[str, Any], finale: str | None) -> dict[str, Any]:
    ep_no = nxt.get("episode_number") or 1
    season_no = nxt.get("season_number") or 1
    # `finale` is only ever looked up for a season that is already underway.
    airing_now = bool(finale)
    return {
        "id": show["id"],
        "title": show.get("name") or "",
        "original_title": show.get("original_name") or "",
        "release_date": finale if airing_now else nxt["air_date"],
        "poster_url": poster(show, POSTER_ROW),
        "overview": show.get("overview") or "",
        "rating": round(show["vote_average"], 1) if show.get("vote_average") else "—",
        "is_series": True,
        "season_number": season_no,
        "is_new_season": season_no > 1 and ep_no == 1,
        # A debuting show (season 1, episode 1) reads very differently
        # from "season 4 of something you already follow", but until now
        # both fell under the same catch-all row — flag it so the tab can
        # offer a "новые сериалы" filter instead of making the user infer
        # it from the date line.
        "is_new_series": season_no == 1 and ep_no == 1,
        "airing_now": airing_now,
    }


async def get_series_releases(region: str = "UA", pages: int = 3) -> list[dict[str, Any]]:
    """Popular TV shows with an episode airing soon — new seasons of
    returning shows AND freshly debuting series, global TMDb discovery,
    independent of the user's own tracked list (unlike the old per-title
    check this replaces). Long-running shows (100+ total episodes — soaps,
    daily procedurals, etc.) are excluded: they always have "a new episode
    soon" by nature and would otherwise crowd out shows actually worth
    noticing here.

    Bug fix: unlike get_now_playing/get_upcoming_theatrical, this used to
    have no caching at all — every call (including every single pagination
    click) re-ran the whole live pipeline (3 discover pages, then a
    get_tv_next_episode and possibly get_season_finale_date call *per*
    show). Besides being slow, that made the result set genuinely
    non-deterministic between two nearly-simultaneous requests (transient
    network hiccups, TMDb's popularity-sorted discover results shifting
    slightly between calls), which showed up as total_pages changing while
    paging through the same listing (e.g. "1/2" then "2/3" a moment
    later). Cache the final result the same way the sibling listings do.
    """
    cache_key = f"series_releases:{region}"
    cached = await get_tmdb_cache(cache_key, DISCOVER_CACHE_TTL)
    if cached is not None:
        return cached

    unique = _unique_by_id(await _discover_airing_shows(region, pages))
    next_eps = await asyncio.gather(*(get_tv_next_episode(r["id"]) for r in unique))
    pairs = [
        (r, nxt) for r, nxt in zip(unique, next_eps)
        if nxt and nxt.get("air_date") and not _is_long_running(nxt)
    ]
    finales = await get_season_finale_dates(pairs)

    out = sorted(
        (_release_row(r, nxt, finale) for (r, nxt), finale in zip(pairs, finales)),
        key=lambda m: m["release_date"],
    )
    await set_tmdb_cache(cache_key, out)
    return out
