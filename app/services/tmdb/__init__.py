"""Async TMDb API service with retry/backoff and response caching.

Split by concern into sibling modules (client/movies/series/studios/
details/helpers); this file re-exports the same public names the old
single-file app/services/tmdb.py exposed, so `from app.services.tmdb import
...` call sites elsewhere in the app don't need to change. The movie- and
series-related helpers used to each live in one file (movies.py, series.py)
— now movies/ and series/ subpackages, split further by concern: movies/
into search.py, info.py, release.py, and listings.py; series/ into
search.py, info.py, episodes.py, releases.py, and tracked.py.
"""
from __future__ import annotations

from .cache_ttl import (
    COMPANY_ID_CACHE_TTL,
    DISCOVER_CACHE_TTL,
    INFO_CACHE_TTL,
    SEARCH_CACHE_TTL,
)
from .client import close_client
from .details import get_details_by_id
from .movies import (
    check_upcoming_released,
    filter_globally_released,
    get_movie_info,
    get_now_playing,
    get_upcoming_theatrical,
    is_digitally_released,
    search_movie_suggestions,
    search_multi_suggestions,
)
from .series import (
    get_season_finale_date,
    get_season_finale_dates,
    get_series_info,
    get_series_releases,
    get_tracked_series_status,
    get_tv_next_episode,
    is_mid_season,
    search_series_suggestions,
)
from .studios import KIDS_GENRE_ID, TALK_GENRE_ID, discover_by_company

__all__ = [
    "close_client",
    "get_details_by_id",
    "check_upcoming_released",
    "filter_globally_released",
    "get_movie_info",
    "get_now_playing",
    "get_upcoming_theatrical",
    "is_digitally_released",
    "search_movie_suggestions",
    "search_multi_suggestions",
    "get_season_finale_date",
    "get_season_finale_dates",
    "is_mid_season",
    "get_series_info",
    "get_series_releases",
    "get_tracked_series_status",
    "get_tv_next_episode",
    "search_series_suggestions",
    "discover_by_company",
    "TALK_GENRE_ID",
    "KIDS_GENRE_ID",
    "INFO_CACHE_TTL",
    "SEARCH_CACHE_TTL",
    "DISCOVER_CACHE_TTL",
    "COMPANY_ID_CACHE_TTL",
]
