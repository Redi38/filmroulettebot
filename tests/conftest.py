"""Shared pytest fixtures.

Settings() (app/config.py) requires TOKEN and TMDB_API_KEY with no
defaults, and is constructed once at import time. These env vars must be
set *before* anything imports app.config for the first time, so they're
set here, at conftest module load — pytest always imports conftest.py
before collecting test modules.
"""
from __future__ import annotations

import os

os.environ.setdefault("TOKEN", "test-token")
os.environ.setdefault("TMDB_API_KEY", "test-tmdb-key")

import pytest


@pytest.fixture
async def db_path(tmp_path, monkeypatch):
    """Point the DB layer at a fresh temp SQLite file for this test.

    app/db/database/connection.py caches a single connection per process
    (see connection.py), so simply patching settings.DB_PATH isn't enough
    once a connection to a previous test's file is already open — we also
    need to close it here so the next conn() call reopens against the new
    path. Cleans up after the test too, so nothing leaks into the next one.
    """
    from app.config import settings
    from app.db.database import close_db

    await close_db()
    path = tmp_path / "test.db"
    monkeypatch.setattr(settings, "DB_PATH", str(path))
    yield str(path)
    await close_db()


@pytest.fixture
async def initialized_db(db_path):
    """Same as db_path, but with the schema already created — for tests
    that talk to app.db.database directly without going through a FastAPI
    app (whose startup event would otherwise call init_db() itself)."""
    from app.db.database import init_db

    await init_db()
    return db_path


@pytest.fixture(autouse=True)
def _reset_spin_state():
    """_spin_cooldown / _last_spin_title (app/web/server/shared/spin_state.py) are
    plain module-level state shared by every test in the session — without
    resetting them, one test's cooldown timestamp (keyed by TestClient's
    fixed "testclient" IP) would leak into the next and cause spurious 429s.
    """
    from app.web.server.shared.spin_state import _last_spin_title, _spin_cooldown

    _spin_cooldown.clear()
    _last_spin_title.clear()
    yield
    _spin_cooldown.clear()
    _last_spin_title.clear()


@pytest.fixture(autouse=True)
def _no_poster_backfill(monkeypatch):
    """resolve_wheel_posters() fires schedule_poster_backfill() for every
    segment with no cached poster, which spawns a fire-and-forget task doing
    a real TMDb request (app/web/server/shared/posters.py). In a test that
    task outlives the request: it keeps running (and holding the shared DB
    locks / TMDb semaphore) on the TestClient's event loop while the test
    seeds via asyncio.run() on another one, or is left mid-flight when that
    loop is torn down. Either way a later test trips "Lock ... is bound to a
    different event loop". Tests are about routing, not TMDb, so make the
    backfill a recorder — `backfill_calls` (below) exposes what was
    scheduled for the tests that care.
    """
    from app.web.server.shared import posters

    calls: list[tuple[str, str, bool | None]] = []

    def _record(cat, title, is_series=None):
        calls.append((cat, title, is_series))

    _record.original = posters.schedule_poster_backfill  # type: ignore[attr-defined]
    monkeypatch.setattr(posters, "schedule_poster_backfill", _record)
    posters._backfill_inflight.clear()
    yield calls
    posters._backfill_inflight.clear()


@pytest.fixture
def backfill_calls(_no_poster_backfill):
    return _no_poster_backfill
