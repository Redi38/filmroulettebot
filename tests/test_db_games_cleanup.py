"""The one-off clean-up of an old "games" list left in existing databases
(app/db/database/schema.py: _migrate_drop_games)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from app.db.database import init_db, save_history
from app.db.database.connection import conn
from app.db.database.schema import DROP_GAMES_MIGRATION_KEY


async def _legacy_games(initial_flag_cleared: bool = True) -> None:
    """Make the current database look like one that still has games in it."""
    async with conn() as db:
        await db.execute("CREATE TABLE games (id INTEGER PRIMARY KEY, title TEXT)")
        await db.execute("CREATE TABLE upcoming_games (id INTEGER PRIMARY KEY, title TEXT)")
        await db.execute("INSERT INTO games (title) VALUES ('Portal'), ('Hades')")
        await db.execute(
            "INSERT INTO history (user_id, category, title, timestamp) "
            "VALUES (0, 'games', 'Portal', 1.0), (0, 'games', 'Hades', 2.0)"
        )
        if initial_flag_cleared:
            await db.execute("DELETE FROM app_settings WHERE key = ?", (DROP_GAMES_MIGRATION_KEY,))
        await db.commit()


async def _tables() -> set[str]:
    async with conn() as db, db.execute("SELECT name FROM sqlite_master WHERE type = 'table'") as cur:
        return {row[0] async for row in cur}


async def _history() -> list[tuple[str, str]]:
    async with conn() as db, db.execute("SELECT category, title FROM history ORDER BY id") as cur:
        return [(row[0], row[1]) async for row in cur]


async def test_removes_games_tables_and_history_rows_and_keeps_the_rest(initialized_db):
    await save_history(0, "movies", "Матрица")
    await _legacy_games()

    await init_db()

    assert not {t for t in await _tables() if "game" in t}
    assert await _history() == [("movies", "Матрица")]
    assert {"movies", "series", "history", "app_settings"} <= await _tables()


async def test_saves_a_readable_copy_before_deleting(initialized_db):
    await _legacy_games()

    await init_db()

    backup = Path(f"{initialized_db}.pre-games-cleanup")
    assert backup.exists()
    with sqlite3.connect(backup) as old:
        assert {r[0] for r in old.execute("SELECT title FROM games")} == {"Portal", "Hades"}
        assert old.execute("SELECT COUNT(*) FROM history WHERE category = 'games'").fetchone()[0] == 2


async def test_runs_only_once(initialized_db):
    await _legacy_games()
    await init_db()
    # Something game-like added later, after the clean-up has been recorded.
    async with conn() as db:
        await db.execute("CREATE TABLE games (id INTEGER PRIMARY KEY)")
        await db.commit()

    await init_db()

    assert "games" in await _tables()


async def test_does_nothing_and_makes_no_backup_when_there_are_no_games(initialized_db):
    await save_history(0, "series", "Тьма")
    async with conn() as db:
        await db.execute("DELETE FROM app_settings WHERE key = ?", (DROP_GAMES_MIGRATION_KEY,))
        await db.commit()

    await init_db()

    assert await _history() == [("series", "Тьма")]
    assert not Path(f"{initialized_db}.pre-games-cleanup").exists()
    async with conn() as db, db.execute(
        "SELECT value FROM app_settings WHERE key = ?", (DROP_GAMES_MIGRATION_KEY,)
    ) as cur:
        assert (await cur.fetchone())[0] == "1"


async def test_a_second_leftover_gets_its_own_backup_not_an_overwrite(initialized_db):
    first = Path(f"{initialized_db}.pre-games-cleanup")
    first.write_text("an earlier backup")
    await _legacy_games()

    await init_db()

    assert first.read_text() == "an earlier backup"
    assert len(list(first.parent.glob(first.name + "-*"))) == 1
