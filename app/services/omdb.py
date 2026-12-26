"""Rotten Tomatoes score from OMDb (https://www.omdbapi.com), looked up by
IMDb id. Optional: without OMDB_API_KEY every lookup returns None.

Never raises: a card without the score is better than no card. Answers
(including "no score") are cached in SQLite; failures (network, bad key,
daily limit) are only remembered in memory for a few minutes, so a broken
OMDb doesn't stall every card and recovers on its own.
"""
from __future__ import annotations

import logging

import httpx

from app.config import settings
from app.db.database import get_tmdb_cache, set_tmdb_cache
from app.inmem import TTLCache

logger = logging.getLogger(__name__)

_URL = "https://www.omdbapi.com/"
_TIMEOUT = 3  # seconds
_CACHE_TTL = 7 * 24 * 3600
_FAILURE_TTL = 10 * 60

_failures: TTLCache[str, bool] = TTLCache(ttl=_FAILURE_TTL)
_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=_TIMEOUT)
    return _client


async def get_rt_rating(imdb_id: str | None) -> str | None:
    """Tomatometer as OMDb formats it (e.g. "91%"), or None."""
    if not settings.OMDB_API_KEY or not imdb_id or _failures.get(imdb_id):
        return None
    cache_key = f"omdb_rt:{imdb_id}"
    cached = await get_tmdb_cache(cache_key, _CACHE_TTL)
    if cached is not None:
        return cached.get("rt")

    try:
        resp = await _get_client().get(_URL, params={"apikey": settings.OMDB_API_KEY, "i": imdb_id})
        resp.raise_for_status()
        data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        # Only the exception type: its message contains the URL with the key.
        logger.warning("OMDb request for %s failed: %s", imdb_id, type(exc).__name__)
        _failures.set(imdb_id, True)
        return None

    rating = next(
        (r.get("Value") for r in data.get("Ratings", []) if r.get("Source") == "Rotten Tomatoes"),
        None,
    )
    await set_tmdb_cache(cache_key, {"rt": rating})
    return rating
