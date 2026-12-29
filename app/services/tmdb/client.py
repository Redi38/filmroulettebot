"""Low-level async HTTP client for the TMDb API: connection reuse plus
retry/backoff on transient failures. All other tmdb_pkg modules call
through `_get` here instead of touching httpx directly."""
from __future__ import annotations

import asyncio
import logging
import random
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# httpx logs every request's full URL at INFO, and both TMDb and OMDb take
# their API key in the query string.
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://api.themoviedb.org/3"
_KEY = settings.TMDB_API_KEY

_MAX_RETRIES = 3
_BACKOFF_BASE = 1.0  # seconds
_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}

# Cap how many TMDb requests can be in flight at once. Without this, a page
# like showcase (routes/showcase.py) that asyncio.gathers several
# discover_by_company() calls in parallel can burst well past what TMDb's
# rate limit tolerates on a cold cache, tripping a wave of 429s instead of
# a few isolated ones the retry/backoff above already handles fine.
_MAX_CONCURRENT_REQUESTS = 8
_semaphore = asyncio.Semaphore(_MAX_CONCURRENT_REQUESTS)

_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=10)
    return _client


async def close_client() -> None:
    """Close the shared client on bot shutdown."""
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


def _redact(value: object) -> str:
    """`value` as text for a log line, with the API key masked: httpx errors
    quote the full request URL."""
    text = str(value)
    return text.replace(_KEY, "***") if _KEY else text


async def _get(path: str, **params: Any) -> dict[str, Any] | None:
    params.setdefault("language", "ru-RU")
    query = {**params, "api_key": _KEY}
    url = f"{BASE_URL}{path}"

    client = _get_client()
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            async with _semaphore:
                resp = await client.get(url, params=query)

            if resp.status_code in _RETRYABLE_STATUSES and attempt < _MAX_RETRIES:
                retry_after = resp.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else _BACKOFF_BASE * (2 ** (attempt - 1))
                delay += random.uniform(0, 0.5)
                logger.warning(
                    "TMDb %s returned %s (attempt %s/%s), retrying in %.1fs",
                    path, resp.status_code, attempt, _MAX_RETRIES, delay,
                )
                await asyncio.sleep(delay)
                continue

            resp.raise_for_status()
            return resp.json()

        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            if attempt < _MAX_RETRIES:
                delay = _BACKOFF_BASE * (2 ** (attempt - 1)) + random.uniform(0, 0.5)
                logger.warning(
                    "TMDb network error on %s (attempt %s/%s): %s",
                    path, attempt, _MAX_RETRIES, _redact(exc),
                )
                await asyncio.sleep(delay)
                continue
            logger.warning("TMDb request failed after %s attempts: %s %s – %s", _MAX_RETRIES, path, _redact(params), _redact(exc))
            return None

        except httpx.HTTPStatusError as exc:
            logger.warning("TMDb request failed: %s %s – %s", path, _redact(params), _redact(exc))
            return None

        except Exception as exc:
            logger.warning("TMDb request failed: %s %s – %s", path, _redact(params), _redact(exc))
            return None

    return None
