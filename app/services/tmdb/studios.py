"""Studio/company discovery (e.g. Marvel Studios, DC Films) — powers the
dedicated Marvel/DC roulette categories, which pull from a company's whole
catalog rather than a free-text search."""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any, NamedTuple

from app.db.database import get_tmdb_cache, set_tmdb_cache
from app.services.titles import norm_title

from .cache_ttl import COMPANY_ID_CACHE_TTL, DISCOVER_CACHE_TTL
from .client import _get
from .helpers import POSTER_ROW, poster

logger = logging.getLogger(__name__)

TALK_GENRE_ID = 10767  # official aftershow/companion podcasts get tagged with this
KIDS_GENRE_ID = 10762  # preschool/toy-line spinoffs (e.g. LEGO shows) get tagged with this


async def _resolve_company_id(name: str) -> int | None:
    """Resolve a studio name to its TMDb company id via search, caching the
    result near-permanently since these ids never change."""
    cache_key = f"company_id:{norm_title(name)}"
    cached = await get_tmdb_cache(cache_key, COMPANY_ID_CACHE_TTL)
    if cached is not None:
        return cached.get("id")
    data = await _get("/search/company", query=name)
    if not data or not data.get("results"):
        return None
    company_id = data["results"][0]["id"]
    await set_tmdb_cache(cache_key, {"id": company_id})
    return company_id


class _Fields(NamedTuple):
    """TMDb names the same things differently for movies and for TV."""
    title: str
    original_title: str
    date: str  # in a result row
    query_date: str  # in the discover query


_MOVIE_FIELDS = _Fields("title", "original_title", "release_date", "primary_release_date")
_TV_FIELDS = _Fields("name", "original_name", "first_air_date", "first_air_date")

MAX_DISCOVER_PAGES = 5


async def _fetch_catalog(
    company_id: int, media_type: str, fields: _Fields, date_filter: bool
) -> tuple[list[dict[str, Any]], bool]:
    """Up to MAX_DISCOVER_PAGES pages of a company's discover results, and
    whether the walk finished cleanly.

    A page that fails (_get gives None once its retries are spent) ends the
    walk early: whatever was read before it is kept, but the second value is
    False so the caller knows the list may be short and must not be cached.
    Reaching the last page, or the page cap, is a clean finish.
    """
    one_year_ago = (datetime.now(UTC) - timedelta(days=365)).strftime("%Y-%m-%d")
    results: list[dict[str, Any]] = []
    for page in range(1, MAX_DISCOVER_PAGES + 1):
        params: dict[str, Any] = {"with_companies": company_id, "page": page}
        if date_filter:
            params["sort_by"] = f"{fields.query_date}.asc"
            params[f"{fields.query_date}.gte"] = one_year_ago
        else:
            params["sort_by"] = "popularity.desc"
        data = await _get(f"/discover/{media_type}", **params)
        if not data:
            return results, False
        results.extend(data.get("results", []))
        if page >= (data.get("total_pages") or 1):
            break
    return results, True


def _without_talk_and_kids(shows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop official aftershow/podcast and preschool toy-line spinoffs."""
    return [
        m for m in shows
        if TALK_GENRE_ID not in (m.get("genre_ids") or [])
        and KIDS_GENRE_ID not in (m.get("genre_ids") or [])
    ]


def _listing_row(m: dict[str, Any], fields: _Fields, is_series: bool) -> dict[str, Any]:
    return {
        "id": m.get("id"),
        "title": m.get(fields.title),
        "original_title": m.get(fields.original_title) or "",
        "release_date": m.get(fields.date) or "",
        "poster_url": poster(m, POSTER_ROW),
        "overview": m.get("overview") or "",
        "rating": round(m["vote_average"], 1) if m.get("vote_average") else "—",
        "is_series": is_series,
    }


async def discover_by_company(
    name: str, *, media_type: str = "movie", date_filter: bool = True
) -> list[dict[str, Any]]:
    """Movies or TV shows from a studio (e.g. Marvel Studios, DC Films),
    spanning roughly the last year through everything TMDb has scheduled —
    callers split this into "released" / "upcoming" against today's date.
    Cached as a whole since it doesn't need to be fresher than a few hours.

    date_filter=False skips the "last year" window entirely and just walks
    the studio's whole catalog sorted by popularity — used to resolve a
    show's TMDb id for "new season" lookups, since a series a user already
    has in their list very likely first aired *more* than a year ago and
    would otherwise never appear in the windowed results at all.
    """
    is_series = media_type == "tv"
    fields = _TV_FIELDS if is_series else _MOVIE_FIELDS
    cache_key = f"discover:{media_type}:{'windowed' if date_filter else 'all'}:{norm_title(name)}"
    cached = await get_tmdb_cache(cache_key, DISCOVER_CACHE_TTL)
    if cached is not None:
        return cached

    company_id = await _resolve_company_id(name)
    if company_id is None:
        return []

    results, complete = await _fetch_catalog(company_id, media_type, fields, date_filter)
    if not complete:
        logger.warning(
            "TMDb discover/%s for company %r (id=%s) failed after %d result(s); not caching it",
            media_type, name, company_id, len(results),
        )
    elif not results:
        logger.warning("TMDb discover/%s returned no results for company %r (id=%s)", media_type, name, company_id)
    if is_series:
        results = _without_talk_and_kids(results)

    out = [_listing_row(m, fields, is_series) for m in results if m.get(fields.date)]
    if complete:
        # A failed or cut-short fetch is returned for this request but not
        # remembered; caching it would hide the studio for DISCOVER_CACHE_TTL.
        await set_tmdb_cache(cache_key, out)
    return out
