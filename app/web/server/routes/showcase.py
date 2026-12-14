"""Studio showcase (Marvel/DC): full catalog browsing split into upcoming/
released/new-seasons, distinct from the roulette pick flow."""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Response

from app.db.database import get_items
from app.services.titles import norm_title
from app.services.tmdb import (
    discover_by_company,
    get_season_finale_dates,
    get_tv_next_episode,
)

from ..shared.listing import with_in_list

router = APIRouter()

# The response carries `in_list`, which is per-user state that changes the
# moment the user adds a title. A max-age here made the browser's HTTP cache
# serve the pre-add response after F5 (a script-issued fetch() happily reuses
# a fresh cache entry), so the "Добавить" button came back for a title that
# was already in the list. `no-cache` still allows storing, but forces a
# revalidation on every use. The expensive TMDb work is cached server-side
# (DISCOVER_CACHE_TTL, see cache_ttl.py), so a repeat request stays cheap.
_SHOWCASE_CACHE_CONTROL = "private, no-cache"

STUDIO_QUERIES = {
    "marvel": ("Marvel Studios",),
    "dc": ("DC Studios",),
}

SHOWCASE_TITLE_BLOCKLIST = (
    "spidey and",
    "krypto saves the day",
    "lego",
    "strange tails",
    "official podcast",
    "get jiro",
    "hot wheels",
)


def _is_showcase_junk(item: dict) -> bool:
    haystack = norm_title(f"{item.get('title', '')} {item.get('original_title', '')}")
    if not haystack:
        return True
    return any(term in haystack for term in SHOWCASE_TITLE_BLOCKLIST)


async def _fetch_catalogs(names: tuple[str, ...]) -> tuple[list[list[dict]], list[list[dict]], list[list[dict]]]:
    """One list per studio name, for each of: movies, TV from the last year
    on, and the studio's whole TV catalog (used to find shows already known
    from earlier seasons)."""
    movie_lists, tv_lists, tv_all_lists = await asyncio.gather(
        asyncio.gather(*(discover_by_company(n, media_type="movie") for n in names)),
        asyncio.gather(*(discover_by_company(n, media_type="tv") for n in names)),
        asyncio.gather(*(discover_by_company(n, media_type="tv", date_filter=False) for n in names)),
    )
    return list(movie_lists), list(tv_lists), list(tv_all_lists)


def _merge_catalog(movie_lists: list[list[dict]], tv_lists: list[list[dict]], tv_all_lists: list[list[dict]]) -> list[dict]:
    """TV shows and movies as one list with each title once.

    Dropped: blocklisted junk, titles already listed (as a title or as an
    earlier item's original title), and "movies" that are really an
    already-listed TV show under its original title. TV comes first so a
    show wins over a movie that shares its name.
    """
    tv_original_keys = {
        norm_title(m.get("original_title") or m.get("title"))
        for lst in (*tv_lists, *tv_all_lists) for m in lst
    }

    seen: set[str] = set()
    merged: list[dict] = []
    for lst in (*tv_lists, *movie_lists):
        for m in lst:
            key = norm_title(m.get("title"))
            original_key = norm_title(m.get("original_title"))
            if not key or key in seen or _is_showcase_junk(m):
                continue
            if not m.get("is_series") and original_key and original_key in tv_original_keys:
                continue
            seen.add(key)
            if original_key:
                seen.add(original_key)
            merged.append(m)
    return merged


def _split_by_release(items: list[dict], today: str) -> tuple[list[dict], list[dict]]:
    """(upcoming soonest-first, released newest-first); today counts as upcoming."""
    upcoming = sorted((m for m in items if m["release_date"] >= today), key=lambda m: m["release_date"])
    released = sorted((m for m in items if m["release_date"] < today), key=lambda m: m["release_date"], reverse=True)
    return upcoming, released


def _tracked_shows(tv_all_lists: list[list[dict]]) -> list[dict]:
    """Each distinct, non-junk show of the whole TV catalog that has a TMDb id."""
    by_title: dict[str, dict] = {}
    for lst in tv_all_lists:
        for m in lst:
            key = norm_title(m.get("title"))
            if key and key not in by_title and not _is_showcase_junk(m):
                by_title[key] = m
    return [m for m in by_title.values() if m.get("id")]


async def _new_seasons(shows: list[dict], own_titles: list[str]) -> list[dict]:
    """The shows that have an unaired episode scheduled, soonest first.

    A show already mid-season is marked `airing_now` and carries its
    `season_finale_date`.
    """
    next_episodes = await asyncio.gather(*(get_tv_next_episode(m["id"]) for m in shows))
    pairs = [(m, nxt) for m, nxt in zip(shows, next_episodes) if nxt]
    finales = await get_season_finale_dates(pairs)

    entries = []
    for (m, nxt), finale in zip(pairs, finales):
        entry = dict(m)
        entry["next_season"] = nxt
        entry["airing_now"] = bool(finale)  # looked up only for a season already underway
        if finale:
            entry["season_finale_date"] = finale
        entries.append(entry)
    return sorted(with_in_list(entries, own_titles), key=lambda m: m["next_season"]["air_date"])


@router.get("/api/showcase/{studio}")
async def api_showcase(studio: str, response: Response) -> dict:
    if studio not in STUDIO_QUERIES:
        raise HTTPException(404, f"Unknown studio: {studio}")
    response.headers["Cache-Control"] = _SHOWCASE_CACHE_CONTROL

    movie_lists, tv_lists, tv_all_lists = await _fetch_catalogs(STUDIO_QUERIES[studio])
    own_titles = await get_items(studio)

    catalog = with_in_list(_merge_catalog(movie_lists, tv_lists, tv_all_lists), own_titles)
    upcoming, released = _split_by_release(catalog, datetime.now(UTC).strftime("%Y-%m-%d"))
    new_seasons = await _new_seasons(_tracked_shows(tv_all_lists), own_titles)
    return {"upcoming": upcoming, "released": released, "new_seasons": new_seasons}
