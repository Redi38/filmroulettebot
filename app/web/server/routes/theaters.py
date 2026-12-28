"""Global TMDb theatrical calendar (now playing / upcoming) and the global
"series releasing soon" list, plus the skip/unskip action shared by both
tabs (they show TMDb discovery data, not the user's own lists). App-wide
settings used here (e.g. the local-only filter) live in settings.py."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Response

from app.db.database import (
    SKIP_SCOPES,
    add_skipped,
    get_bool_setting,
    get_items,
    get_skipped,
    get_upcoming_movies,
    remove_skipped,
)
from app.inmem import TTLCache
from app.services.tmdb import (
    filter_globally_released,
    get_now_playing,
    get_series_releases,
    get_upcoming_theatrical,
    is_digitally_released,
)
from app.utils import paginate

from ..shared.bodies import SkipBody
from ..shared.constants import NOW_PLAYING_MAX_AGE_DAYS, THEATERS_PAGE_SIZE
from ..shared.listing import apply_user_state, require_choice

router = APIRouter()

# Both responses embed per-user state (`in_list`, skipped titles), so they
# must not be served from the browser's HTTP cache without revalidation —
# otherwise F5 right after an add brings the "Добавить" button back. See
# the same note in showcase.py; TMDb data is cached server-side anyway.
_THEATERS_CACHE_CONTROL = "private, no-cache"

ORDERS = ("default", "date")
DIGITAL_FILTERS = ("all", "digital", "cinema")


def _ordered(items: list[dict[str, Any]], order: str) -> list[dict[str, Any]]:
    """Optionally re-sort a listing by release date, ascending.

    This exists for the "По дням" view. Both theatrical listings arrive
    in TMDb's popularity order, so slicing them into pages and then
    grouping each page by day gave every page its own calendar starting
    from that page's earliest date — page 2 read as a restart of page 1
    rather than a continuation. Ordering has to happen here, across the
    whole list, because paginate() runs below.

    Undated entries sort last rather than first, which an empty string
    would otherwise do. `order` must already have been validated against
    ORDERS by the caller.
    """
    if order != "date":
        return items
    return sorted(items, key=lambda m: (not m.get("release_date"), m.get("release_date") or ""))


def _page(items: list[dict[str, Any]], page: int, order: str) -> tuple[list[dict[str, Any]], int, int]:
    """Order the whole list, then cut one page: (items, clamped page, total pages)."""
    return paginate(_ordered(items, order), page, THEATERS_PAGE_SIZE)

_PROCESSED_CACHE_TTL = 300
# Keys are "now_playing:<bool>" / "upcoming:<bool>", so a handful at most.
_processed_cache: TTLCache[str, list[dict[str, Any]]] = TTLCache(ttl=_PROCESSED_CACHE_TTL, max_entries=16)


async def _processed_listing(
    key: str,
    fetch: Callable[[], Awaitable[list[dict[str, Any]]]],
    released_since: str,
    hide_local_only: bool,
    enrich: Callable[[list[dict[str, Any]]], Awaitable[None]] | None = None,
) -> list[dict[str, Any]]:
    """One theatrical listing, ready for per-user filtering: fetched, cut to
    release dates from `released_since`, optionally stripped of local-only
    titles and enriched, then cached under `key`."""
    cached = _processed_cache.get(key)
    if cached is not None:
        return cached

    movies = [m for m in await fetch() if m.get("release_date", "") >= released_since]
    if hide_local_only:
        movies = await filter_globally_released(movies)
    if enrich:
        await enrich(movies)

    _processed_cache.set(key, movies)
    return movies


async def _flag_digital_releases(movies: list[dict[str, Any]]) -> None:
    with_id = [m for m in movies if m.get("id")]
    flags = await asyncio.gather(*(is_digitally_released(m["id"], m["release_date"]) for m in with_id))
    for m, flag in zip(with_id, flags):
        m["digitally_released"] = flag


def _days_ago(days: int) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).strftime("%Y-%m-%d")


async def _get_processed_now_playing(hide_local_only: bool) -> list[dict[str, Any]]:
    return await _processed_listing(
        f"now_playing:{hide_local_only}",
        get_now_playing,
        _days_ago(NOW_PLAYING_MAX_AGE_DAYS),
        hide_local_only,
        enrich=_flag_digital_releases,
    )


async def _get_processed_upcoming(hide_local_only: bool) -> list[dict[str, Any]]:
    return await _processed_listing(
        f"upcoming:{hide_local_only}", get_upcoming_theatrical, _days_ago(0), hide_local_only
    )


def _filter_digital(movies: list[dict[str, Any]], digital: str) -> list[dict[str, Any]]:
    """"Уже в цифре" / "Только в кино"; `digital` is one of DIGITAL_FILTERS."""
    if digital == "all":
        return movies
    wanted = digital == "digital"
    return [m for m in movies if bool(m.get("digitally_released")) is wanted]


def _column(name: str, movies: list[dict[str, Any]], page: int, order: str) -> dict[str, Any]:
    """The response fields for one of the two theatrical columns."""
    items, page, total_pages = _page(movies, page, order)
    return {name: items, f"{name}_page": page, f"{name}_total_pages": total_pages, f"{name}_total": len(movies)}


@router.get("/api/theaters")
async def api_theaters(
    response: Response,
    now_playing_page: int = 1,
    upcoming_page: int = 1,
    added: str = "all",
    hide_local_only: bool | None = None,
    digital: str = "all",
    order: str = "default",
) -> dict:
    """TMDb's own "now playing" / "upcoming" theatrical calendars — global,
    not tied to any studio, unlike /api/showcase/{studio}. Movies and
    cartoons only; series live on their own /api/series-releases tab.

    hide_local_only mirrors the "hide_local_only_afisha" setting and is
    normally passed explicitly by the front end (which already loads that
    setting to draw the toggle button) — that's what makes this request's
    URL actually change when the toggle changes, which matters because this
    endpoint sets a client-cacheable Cache-Control header: an identical URL
    before/after flipping the setting would otherwise let the *browser's*
    HTTP cache silently keep serving the pre-toggle response for up to 45s,
    no matter what the DB setting says. When the param is omitted (older
    cached pages, non-browser callers), fall back to reading the setting
    from the DB as before.

    `digital` is applied here rather than in the browser because this
    endpoint paginates: narrowing a page the server had already cut to
    THEATERS_PAGE_SIZE would leave the page counter describing the
    unfiltered list. `order` is here for the same reason — see _ordered().
    """
    require_choice(order, ORDERS, "order")
    require_choice(digital, DIGITAL_FILTERS, "digital filter")
    response.headers["Cache-Control"] = _THEATERS_CACHE_CONTROL
    if hide_local_only is None:
        hide_local_only = await get_bool_setting("hide_local_only_afisha")
    (now_playing, upcoming), (own_movies, own_cartoons, own_upcoming, skipped_now, skipped_upcoming) = (
        await asyncio.gather(
            asyncio.gather(
                _get_processed_now_playing(hide_local_only),
                _get_processed_upcoming(hide_local_only),
            ),
            asyncio.gather(
                get_items("movies"),
                get_items("cartoons"),
                get_upcoming_movies(),
                get_skipped("theaters_now_playing"),
                get_skipped("theaters_upcoming"),
            ),
        )
    )

    now_playing = apply_user_state(
        now_playing, own=(*own_movies, *own_cartoons), skipped=skipped_now, added=added
    )
    upcoming = apply_user_state(
        upcoming, own=own_upcoming, skipped=skipped_upcoming, added=added
    )

    # The digital filter is now-playing only: nothing in the upcoming column
    # has a digital release yet by definition.
    return {
        **_column("now_playing", _filter_digital(now_playing, digital), now_playing_page, order),
        **_column("upcoming", upcoming, upcoming_page, order),
    }


# Which flag on a release row each non-"all" `status` filter keys on.
_SERIES_STATUS_FLAGS = {"new_series": "is_new_series", "new_season": "is_new_season", "airing": "airing_now"}
SERIES_STATUSES = ("all", *_SERIES_STATUS_FLAGS)


@router.get("/api/series-releases")
async def api_series_releases(
    response: Response, page: int = 1, added: str = "all", status: str = "all", order: str = "default"
) -> dict:
    """Popular TV shows airing new seasons/episodes soon — global TMDb
    discovery (not tied to the user's own series list), separate from the
    movies/cartoons-only /api/theaters tab. Rating 7+ only.

    `status` narrows by what kind of premiere a row actually is — a
    debuting show, the start of a new season, or a season already midway
    through airing. The date line has always distinguished the three
    visually, but nothing could filter on them. As with `digital` on
    /api/theaters, this runs before paginate() so the page counter keeps
    describing the list actually being shown."""
    require_choice(order, ORDERS, "order")
    require_choice(status, SERIES_STATUSES, "status")
    response.headers["Cache-Control"] = _THEATERS_CACHE_CONTROL
    releases, own_series, skipped = await asyncio.gather(
        get_series_releases(), get_items("series"), get_skipped("series_releases"),
    )
    releases = [m for m in releases if isinstance(m.get("rating"), (int, float)) and m["rating"] >= 7]
    releases = apply_user_state(releases, own=own_series, skipped=skipped, added=added)
    if status != "all":
        flag = _SERIES_STATUS_FLAGS[status]
        releases = [m for m in releases if m.get(flag)]

    items, page, total_pages = _page(releases, page, order)
    return {"releases": items, "page": page, "total_pages": total_pages, "total": len(releases)}


@router.post("/api/skip")
async def api_skip(body: SkipBody) -> dict:
    """Hide a title from Афиша/Премьеры сериалов — it's not user-list data
    (these tabs show global TMDb discovery, not the user's own titles), so
    "not interested" is tracked separately per tab via skipped_titles."""
    if body.scope not in SKIP_SCOPES:
        raise HTTPException(400, f"Unknown skip scope: {body.scope!r}")
    await add_skipped(body.scope, body.title)
    return {"ok": True}


@router.post("/api/unskip")
async def api_unskip(body: SkipBody) -> dict:
    if body.scope not in SKIP_SCOPES:
        raise HTTPException(400, f"Unknown skip scope: {body.scope!r}")
    await remove_skipped(body.scope, body.title)
    return {"ok": True}
