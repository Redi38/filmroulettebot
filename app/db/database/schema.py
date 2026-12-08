"""Table creation and one-off migrations, run once at startup via init_db()."""
from __future__ import annotations

import logging
import time
from pathlib import Path

import aiosqlite

from app.config import settings

from .connection import NOCASE_TABLES, conn

logger = logging.getLogger(__name__)


async def _migrate_to_nocase(db: aiosqlite.Connection, table: str) -> None:
    """If `table` exists but its `title` column isn't COLLATE UNICODE_NOCASE
    (our custom Unicode-aware collation — see connection.py), rebuild it with
    the new schema, migrating data and merging case-insensitive duplicates
    (first occurrence wins, rest are dropped silently). This also re-runs
    for tables previously migrated to the old built-in COLLATE NOCASE, which
    only case-folds ASCII and misses duplicates like 'Матрица' / 'матрица'."""
    async with db.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
    ) as cur:
        row = await cur.fetchone()

    if row is None:
        return

    create_sql = row[0] or ""
    if "COLLATE UNICODE_NOCASE" in create_sql.upper():
        return

    logger.info("Migration: rebuilding table %r with COLLATE UNICODE_NOCASE on title…", table)

    tmp_table = f"{table}__new_nocase"
    await db.execute(f"DROP TABLE IF EXISTS {tmp_table}")
    await db.execute(
        f"CREATE TABLE {tmp_table} "
        f"(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT UNIQUE NOT NULL COLLATE UNICODE_NOCASE)"
    )

    async with db.execute(f"SELECT title FROM {table} ORDER BY id ASC") as cur:
        titles = [r[0] async for r in cur]

    dropped: list[str] = []
    for title in titles:
        result = await db.execute(
            f"INSERT OR IGNORE INTO {tmp_table} (title) VALUES (?)", (title,)
        )
        if result.rowcount == 0:
            dropped.append(title)

    await db.execute(f"DROP TABLE {table}")
    await db.execute(f"ALTER TABLE {tmp_table} RENAME TO {table}")

    if dropped:
        logger.warning(
            "Migration: table %r had %d case-insensitive duplicate(s) merged away: %s",
            table, len(dropped), dropped,
        )
    logger.info(
        "Migration: table %r rebuilt with UNICODE_NOCASE (%d rows kept).", table, len(titles) - len(dropped)
    )


async def _migrate_skipped_titles_to_nocase(db: aiosqlite.Connection) -> None:
    """Same problem, different shape: skipped_titles has a composite
    (scope, title) primary key instead of an autoincrement id, so it can't
    reuse _migrate_to_nocase's rebuild logic above."""
    async with db.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'skipped_titles'"
    ) as cur:
        row = await cur.fetchone()

    if row is None:
        return

    create_sql = row[0] or ""
    if "COLLATE UNICODE_NOCASE" in create_sql.upper():
        return

    logger.info("Migration: rebuilding skipped_titles with COLLATE UNICODE_NOCASE on title…")

    await db.execute("DROP TABLE IF EXISTS skipped_titles__new_nocase")
    await db.execute(
        "CREATE TABLE skipped_titles__new_nocase ("
        "scope TEXT NOT NULL, title TEXT NOT NULL COLLATE UNICODE_NOCASE, PRIMARY KEY (scope, title))"
    )

    async with db.execute("SELECT scope, title FROM skipped_titles") as cur:
        rows = [(r[0], r[1]) async for r in cur]

    dropped = 0
    for scope, title in rows:
        result = await db.execute(
            "INSERT OR IGNORE INTO skipped_titles__new_nocase (scope, title) VALUES (?, ?)",
            (scope, title),
        )
        if result.rowcount == 0:
            dropped += 1

    await db.execute("DROP TABLE skipped_titles")
    await db.execute("ALTER TABLE skipped_titles__new_nocase RENAME TO skipped_titles")

    if dropped:
        logger.warning("Migration: skipped_titles had %d case-insensitive duplicate(s) merged away.", dropped)
    logger.info("Migration: skipped_titles rebuilt with UNICODE_NOCASE (%d rows kept).", len(rows) - dropped)


async def _migrate_add_is_series(db: aiosqlite.Connection, table: str) -> None:
    """Add an is_series column (NULL = unknown/legacy row) to a category
    table if it's missing. Lets add/rename persist which TMDb result type
    the user actually picked, so poster lookups for dc/marvel — which can
    have both a movie and a series sharing the same title (e.g. "Фонари")
    — read the cache entry the user chose instead of always guessing
    movie-first (see posters.py lookup_poster_info)."""
    async with db.execute(f"PRAGMA table_info({table})") as cur:
        cols = {row[1] async for row in cur}
    if not cols or "is_series" in cols:
        return
    logger.info("Migration: adding is_series to %r…", table)
    await db.execute(f"ALTER TABLE {table} ADD COLUMN is_series INTEGER")


async def _migrate_add_position(db: aiosqlite.Connection, table: str) -> None:
    """Add a position column to a category table if it's missing, backfilled
    from the existing id order so nothing's list order changes the moment
    this migration runs. Lets rows be reordered independently of insertion
    order (see items.py's move_item) — the weighted roulette mode reads a
    title's odds straight from its rank in this order (see
    app/services/titles.py title_weights), so moving a title up/down in the
    web list is how a user adjusts its weight."""
    async with db.execute(f"PRAGMA table_info({table})") as cur:
        cols = {row[1] async for row in cur}
    if not cols or "position" in cols:
        return
    logger.info("Migration: adding position to %r…", table)
    await db.execute(f"ALTER TABLE {table} ADD COLUMN position INTEGER")
    await db.execute(f"UPDATE {table} SET position = id WHERE position IS NULL")


async def _migrate_add_added_at(db: aiosqlite.Connection, table: str) -> None:
    """Add an added_at column (unix seconds, REAL — same unit as history's
    timestamp) to a category table if it's missing. Powers the small
    "added on <date>" label under each title in the web list. Rows that
    predate the column stay NULL on purpose: there is no way to know when
    they were really added, and a made-up date would be worse than none."""
    async with db.execute(f"PRAGMA table_info({table})") as cur:
        cols = {row[1] async for row in cur}
    if not cols or "added_at" in cols:
        return
    logger.info("Migration: adding added_at to %r…", table)
    await db.execute(f"ALTER TABLE {table} ADD COLUMN added_at REAL")


# Recorded in app_settings once the games clean-up has run, so it runs a single time.
DROP_GAMES_MIGRATION_KEY = "migration_drop_games_v1"


async def _migrate_drop_games(db: aiosqlite.Connection) -> None:
    """One-off: remove the leftovers of an old "games" list — any table with
    "game" in its name, and history rows filed under a games category. No
    version of this app has a games category, so whatever is there is stale and
    only shows up as an unknown entry in the history.

    Nothing is dropped without a copy: when there is something to remove, the
    whole database is first saved next to the original (`<db>.pre-games-cleanup`).
    The key in app_settings makes this run once, so a table added later is never
    touched.
    """
    async with db.execute(
        "SELECT value FROM app_settings WHERE key = ?", (DROP_GAMES_MIGRATION_KEY,)
    ) as cur:
        if await cur.fetchone():
            return

    async with db.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' "
        "AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\' AND lower(name) LIKE '%game%'"
    ) as cur:
        tables = [row[0] async for row in cur]
    async with db.execute(
        "SELECT COUNT(*) FROM history WHERE lower(category) LIKE '%game%'"
    ) as cur:
        row = await cur.fetchone()
        history_rows = row[0] if row else 0

    if tables or history_rows:
        backup = _backup_path()
        logger.info("Migration: removing games leftovers (backup: %s)…", backup)
        # VACUUM INTO writes a consistent copy of the live database.
        await db.execute("VACUUM INTO ?", (str(backup),))
        for name in tables:
            await db.execute('DROP TABLE IF EXISTS "%s"' % name.replace('"', '""'))
        await db.execute("DELETE FROM history WHERE lower(category) LIKE '%game%'")
        logger.info("Dropped tables %s and %d history rows.", tables or "none", history_rows)

    await db.execute(
        "INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, '1')",
        (DROP_GAMES_MIGRATION_KEY,),
    )
    await db.commit()


def _backup_path() -> Path:
    path = Path(f"{settings.DB_PATH}.pre-games-cleanup")
    return path if not path.exists() else path.with_name(f"{path.name}-{int(time.time())}")


async def init_db() -> None:
    """Create tables and run migrations."""
    async with conn() as db:
        async with db.execute("PRAGMA table_info(history)") as cur:
            cols = {row[1] async for row in cur}
        if cols and "user_id" not in cols:
            logger.info("Migration: adding user_id to history…")
            await db.execute(
                "ALTER TABLE history ADD COLUMN user_id INTEGER NOT NULL DEFAULT 0"
            )
        if cols and "resolved_type" not in cols:
            logger.info("Migration: adding resolved_type/resolved_new_title to history…")
            await db.execute(
                "ALTER TABLE history ADD COLUMN resolved_type TEXT"
            )
            await db.execute(
                "ALTER TABLE history ADD COLUMN resolved_new_title TEXT"
            )
        await db.commit()

        for table in NOCASE_TABLES:
            await _migrate_to_nocase(db, table)
        await _migrate_skipped_titles_to_nocase(db)
        for table in NOCASE_TABLES:
            await _migrate_add_is_series(db, table)
        await db.commit()

        for table in NOCASE_TABLES:
            await _migrate_add_position(db, table)
        await db.commit()

        for table in NOCASE_TABLES:
            await _migrate_add_added_at(db, table)
        await db.commit()

        await db.executescript(
            """
            CREATE TABLE IF NOT EXISTS history (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id   INTEGER NOT NULL DEFAULT 0,
                category  TEXT    NOT NULL,
                title     TEXT    NOT NULL,
                timestamp REAL    NOT NULL,
                resolved_type      TEXT,
                resolved_new_title TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_history_user_category_ts
                ON history (user_id, category, timestamp);

            CREATE TABLE IF NOT EXISTS movies        (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT UNIQUE NOT NULL COLLATE UNICODE_NOCASE, is_series INTEGER, position INTEGER, added_at REAL);
            CREATE TABLE IF NOT EXISTS cartoons      (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT UNIQUE NOT NULL COLLATE UNICODE_NOCASE, is_series INTEGER, position INTEGER, added_at REAL);
            CREATE TABLE IF NOT EXISTS series        (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT UNIQUE NOT NULL COLLATE UNICODE_NOCASE, is_series INTEGER, position INTEGER, added_at REAL);
            CREATE TABLE IF NOT EXISTS dc            (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT UNIQUE NOT NULL COLLATE UNICODE_NOCASE, is_series INTEGER, position INTEGER, added_at REAL);
            CREATE TABLE IF NOT EXISTS marvel        (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT UNIQUE NOT NULL COLLATE UNICODE_NOCASE, is_series INTEGER, position INTEGER, added_at REAL);
            CREATE TABLE IF NOT EXISTS upcoming_movies (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT UNIQUE NOT NULL COLLATE UNICODE_NOCASE, is_series INTEGER, position INTEGER, added_at REAL);
            CREATE TABLE IF NOT EXISTS tracked_series  (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT UNIQUE NOT NULL COLLATE UNICODE_NOCASE, is_series INTEGER, position INTEGER, added_at REAL);

            CREATE TABLE IF NOT EXISTS tmdb_cache (
                cache_key TEXT PRIMARY KEY,
                payload   TEXT NOT NULL,
                cached_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_tmdb_cache_cached_at ON tmdb_cache (cached_at);

            CREATE TABLE IF NOT EXISTS skipped_titles (
                scope TEXT NOT NULL,
                title TEXT NOT NULL COLLATE UNICODE_NOCASE,
                PRIMARY KEY (scope, title)
            );

            CREATE TABLE IF NOT EXISTS app_settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        await db.commit()

        await _migrate_drop_games(db)
    logger.info("DB initialised.")
