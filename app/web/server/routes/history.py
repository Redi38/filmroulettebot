"""Pick history: recent list, export, per-entry delete, and per-category clear."""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from app.db.database import (
    clear_history_category,
    delete_history_entry,
    get_recent_history,
    resolve_history_entry,
)

from ..shared import history_export
from ..shared.bodies import DeleteHistoryEntryBody, ResolveBody
from ..shared.constants import ROULETTE_CATEGORIES
from ..shared.validation import check_category, valid_category

router = APIRouter()


MAX_HISTORY_LIMIT = 1000


def _history_category(category: str | None) -> str | None:
    """The optional ?category= of the history endpoints: a list that has a
    roulette (so a history), or empty / "all" for every one of them."""
    if not category or category == "all":
        return None
    check_category(category)
    return category


@router.get("/api/history")
async def api_history(
    limit: int = Query(50, ge=1, le=MAX_HISTORY_LIMIT), category: str | None = None
) -> dict:
    return {"items": await get_recent_history(limit, _history_category(category))}


_EXPORT_FORMATS = {
    "csv": (history_export.to_csv, "text/csv; charset=utf-8"),
    "json": (history_export.to_json, "application/json; charset=utf-8"),
}


@router.get("/api/history/export")
async def api_history_export(
    format: Literal["csv", "json"] = "csv",
    category: str | None = None,
    # The browser's own offset (minutes east of UTC), so the dates in the file
    # match the ones on screen.
    tz_offset: int = Query(0, ge=-14 * 60, le=14 * 60),
) -> Response:
    """The whole stored history as a download, newest first. Marvel/DC lot
    picks are left out unless asked for by name, like in the panel itself."""
    cat = _history_category(category)
    # One query per list, merged: filtering the lots out of a single size-limited
    # query could let them push real picks past the limit.
    items = [
        e
        for c in ([cat] if cat else ROULETTE_CATEGORIES)
        for e in await get_recent_history(MAX_HISTORY_LIMIT, c)
    ]
    items.sort(key=lambda e: e["timestamp"], reverse=True)
    render, media_type = _EXPORT_FORMATS[format]
    filename = f"film-roulette-history-{cat or 'all'}-{date.today().isoformat()}.{format}"
    return Response(
        render(items, tz_offset),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/api/history/resolve")
async def api_history_resolve(body: ResolveBody) -> dict:
    """Persist that a history pick was confirmed/turned into a sequel/deleted,
    so the "Подтвердить" button disappears for every device — not just the
    one that resolved it (previously tracked only in that browser's
    localStorage)."""
    ok = await resolve_history_entry(
        body.category, body.title, body.timestamp, body.resolved_type, body.new_title
    )
    if not ok:
        raise HTTPException(404, "History entry not found")
    return {"ok": True}


@router.post("/api/history/delete")
async def api_history_delete_entry(body: DeleteHistoryEntryBody) -> dict:
    """Remove one history pick (the per-item 'Очистить' button) without
    touching the title's list membership or the rest of the category's
    history — distinct from /api/history/{cat}/clear, which wipes the
    whole category."""
    check_category(body.category)
    ok = await delete_history_entry(body.category, body.title, body.timestamp)
    if not ok:
        raise HTTPException(404, "History entry not found")
    return {"ok": True}


@router.post("/api/history/{cat}/clear")
async def api_history_clear(cat: str = Depends(valid_category)) -> dict:
    await clear_history_category(cat)
    return {"ok": True}
