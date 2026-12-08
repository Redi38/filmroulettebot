"""History search/export support: the category filter and larger limits of
GET /api/history, the CSV / JSON export, and the web UI's own retention limit."""
from __future__ import annotations

import asyncio
import csv
import io
import json

import pytest
from fastapi.testclient import TestClient

from app.db.database import resolve_history_entry, save_history
from app.web.server.shared import history_export

pytestmark = pytest.mark.usefixtures("db_path")


@pytest.fixture
def client():
    from app.web.server import app as web_app

    with TestClient(web_app) as c:
        yield c


def _seed(*picks: tuple[str, str], user_id: int = 0, limit: int | None = None) -> list[float]:
    async def _do():
        return [await save_history(user_id, cat, title, limit=limit) for cat, title in picks]

    return asyncio.run(_do())


def _resolve(category: str, title: str, ts: float, resolved_type: str, new_title: str | None = None) -> None:
    asyncio.run(resolve_history_entry(category, title, ts, resolved_type, new_title))


# --- GET /api/history ----------------------------------------------------

def test_history_can_be_narrowed_to_one_category(client):
    _seed(("movies", "A"), ("series", "B"), ("movies", "C"))
    items = client.get("/api/history", params={"category": "movies"}).json()["items"]
    assert [e["title"] for e in items] == ["C", "A"]


def test_history_category_all_means_everything(client):
    _seed(("movies", "A"), ("series", "B"))
    assert len(client.get("/api/history", params={"category": "all"}).json()["items"]) == 2


def test_history_rejects_an_unknown_category(client):
    assert client.get("/api/history", params={"category": "nope"}).status_code == 404


@pytest.mark.parametrize("limit", [0, -1, 1001])
def test_history_limit_is_bounded(client, limit):
    assert client.get("/api/history", params={"limit": limit}).status_code == 422


def test_history_allows_more_than_the_old_default_page(client):
    _seed(*[("movies", f"T{i}") for i in range(60)], limit=500)
    assert len(client.get("/api/history", params={"limit": 500}).json()["items"]) == 60


# --- retention -----------------------------------------------------------

async def _titles(category: str) -> list[str]:
    from app.db.database import get_recent_history

    return [e["title"] for e in await get_recent_history(1000, category)]


async def test_save_history_keeps_the_bot_limit_by_default(initialized_db):
    from app.config import settings

    for i in range(15):
        await save_history(0, "series", f"T{i}")
    kept = await _titles("series")
    assert len(kept) == settings.HISTORY_CLEAR_LIMIT
    assert kept[0] == "T14"  # newest survives


async def test_save_history_accepts_a_larger_limit(initialized_db):
    for i in range(15):
        await save_history(0, "series", f"T{i}", limit=500)
    assert len(await _titles("series")) == 15


def test_web_spin_uses_the_web_history_limit(monkeypatch):
    """The routes pass settings.WEB_HISTORY_LIMIT, not the bot's small limit."""
    import inspect

    from app.web.server.routes import spin

    source = inspect.getsource(spin)
    assert source.count("limit=settings.WEB_HISTORY_LIMIT") == 2


# --- export --------------------------------------------------------------

def _parse_csv(text: str) -> list[list[str]]:
    assert text.startswith("\ufeff")
    return list(csv.reader(io.StringIO(text[1:]), delimiter=";"))


def test_csv_export_has_header_rows_and_statuses(client):
    ts = _seed(("movies", "Матрица"), ("series", "Тьма"), ("cartoons", "Вольт"))
    _resolve("movies", "Матрица", ts[0], "sequel", "Матрица: Перезагрузка")
    _resolve("series", "Тьма", ts[1], "delete")
    r = client.get("/api/history/export")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert 'filename="film-roulette-history-all-' in r.headers["content-disposition"]
    rows = _parse_csv(r.content.decode("utf-8"))
    assert rows[0] == list(history_export.CSV_HEADER)
    by_title = {row[2]: row for row in rows[1:]}
    assert by_title["Матрица"][1:] == ["Фильмы", "Матрица", "Сиквел", "Матрица: Перезагрузка"]
    assert by_title["Тьма"][3] == "Удалён"
    assert by_title["Вольт"][3] == "Ожидает" and by_title["Вольт"][4] == ""
    assert [row[2] for row in rows[1:]] == ["Вольт", "Тьма", "Матрица"]  # newest first


def test_export_can_be_limited_to_one_category(client):
    _seed(("movies", "A"), ("series", "B"))
    rows = _parse_csv(client.get("/api/history/export", params={"category": "series"}).content.decode())
    assert [r[2] for r in rows[1:]] == ["B"]


def test_export_leaves_marvel_and_dc_lot_picks_out_unless_asked_for(client):
    _seed(("movies", "A"), ("marvel", "Iron Man"))
    everything = _parse_csv(client.get("/api/history/export").content.decode())
    assert [r[2] for r in everything[1:]] == ["A"]
    marvel = _parse_csv(client.get("/api/history/export", params={"category": "marvel"}).content.decode())
    assert [r[2] for r in marvel[1:]] == ["Iron Man"]


def test_empty_history_exports_just_the_header(client):
    rows = _parse_csv(client.get("/api/history/export").content.decode())
    assert rows == [list(history_export.CSV_HEADER)]


def test_json_export(client):
    ts = _seed(("movies", "A"))
    _resolve("movies", "A", ts[0], "watched")
    r = client.get("/api/history/export", params={"format": "json"})
    assert r.headers["content-type"].startswith("application/json")
    assert r.headers["content-disposition"].endswith('.json"')
    [row] = json.loads(r.content)
    assert row["title"] == "A" and row["category"] == "movies" and row["status"] == "watched"
    assert row["timestamp"] == ts[0] and row["new_title"] is None


def test_export_rejects_bad_parameters(client):
    assert client.get("/api/history/export", params={"format": "xml"}).status_code == 422
    assert client.get("/api/history/export", params={"category": "nope"}).status_code == 404
    assert client.get("/api/history/export", params={"tz_offset": 99999}).status_code == 422


def test_export_dates_follow_the_viewers_time_zone():
    entry = {"category": "movies", "title": "A", "timestamp": 1_700_000_000.0}  # 2023-11-14 22:13:20 UTC
    assert history_export.format_timestamp(entry["timestamp"]) == "2023-11-14 22:13:20"
    assert history_export.format_timestamp(entry["timestamp"], 180) == "2023-11-15 01:13:20"
    assert history_export.format_timestamp(entry["timestamp"], -300) == "2023-11-14 17:13:20"


@pytest.mark.parametrize("title", ["=SUM(A1)", "+1", "-1", "@x"])
def test_csv_titles_cannot_inject_formulas(title):
    row = _parse_csv(history_export.to_csv([{"category": "movies", "title": title, "timestamp": 0.0}]))[1]
    assert row[2] == "'" + title


def test_csv_quotes_delimiters_and_newlines_in_titles():
    title = 'Он сказал: "Да"; потом\nушёл'
    row = _parse_csv(history_export.to_csv([{"category": "movies", "title": title, "timestamp": 0.0}]))[1]
    assert row[2] == title
