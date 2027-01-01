"""Async SQLite layer using aiosqlite.

Split by concern into sibling modules (connection/schema/items/cache/
history/upcoming/skipped); this file re-exports the same public names the
old single-file app/db/database.py exposed, so `from app.db.database import
...` call sites elsewhere in the app don't need to change.
"""
from __future__ import annotations

from .cache import (
    clear_mem_cache,
    delete_tmdb_cache,
    get_tmdb_cache,
    get_tmdb_cache_many,
    set_tmdb_cache,
)
from .connection import close_db as _close_db_connections
from .history import (
    clear_all_history,
    clear_history_category,
    clear_user_history,
    delete_history_entry,
    get_recent_history,
    load_history,
    resolve_history_entry,
    save_history,
)
from .items import (
    add_item,
    delete_item,
    delete_item_by_id,
    get_item_counts,
    get_item_is_series,
    get_item_title,
    get_items,
    get_items_with_ids,
    item_exists,
    item_exists_other_id,
    move_item,
    rename_item,
    rename_item_by_id,
)
from .schema import init_db
from .settings import get_all_settings, get_bool_setting, get_setting, set_setting
from .skipped import SKIP_SCOPES, add_skipped, get_skipped, remove_skipped
from .upcoming import (
    add_upcoming_movie,
    delete_upcoming_movie,
    delete_upcoming_movie_by_id,
    get_upcoming_movies,
    get_upcoming_movies_with_ids,
    move_upcoming_movie,
    rename_upcoming_movie_by_id,
    upcoming_title_taken_by_other,
)


async def close_db() -> None:
    """Close both DB connections (see connection.py) and drop the
    in-process poster/TMDb cache (see cache.py). The two need to go
    together: once the underlying SQLite file could be a different file
    afterwards (tests reset settings.DB_PATH between cases; a real process
    would just be shutting down), any entry still sitting in the
    in-process cache would otherwise outlive the connection it came from."""
    await _close_db_connections()
    clear_mem_cache()


__all__ = [
    "init_db",
    "close_db",
    "get_item_counts",
    "get_item_is_series",
    "get_item_title",
    "get_items",
    "get_items_with_ids",
    "item_exists",
    "item_exists_other_id",
    "add_item",
    "delete_item",
    "delete_item_by_id",
    "rename_item",
    "rename_item_by_id",
    "move_item",
    "delete_tmdb_cache",
    "get_tmdb_cache",
    "get_tmdb_cache_many",
    "set_tmdb_cache",
    "load_history",
    "get_recent_history",
    "save_history",
    "resolve_history_entry",
    "clear_user_history",
    "clear_all_history",
    "clear_history_category",
    "delete_history_entry",
    "get_upcoming_movies",
    "get_upcoming_movies_with_ids",
    "add_upcoming_movie",
    "move_upcoming_movie",
    "delete_upcoming_movie",
    "delete_upcoming_movie_by_id",
    "rename_upcoming_movie_by_id",
    "upcoming_title_taken_by_other",
    "SKIP_SCOPES",
    "get_skipped",
    "add_skipped",
    "remove_skipped",
    "get_setting",
    "set_setting",
    "get_bool_setting",
    "get_all_settings",
]
