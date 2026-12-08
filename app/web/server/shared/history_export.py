"""Turning the pick history into a downloadable file (CSV or JSON).

Kept apart from the route so the formatting can be tested without a server.
"""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timedelta, timezone
from typing import Any

from app.services.categories import CATEGORY_SHORT_LABELS

# resolved_type is stored as free text by the confirm / sequel / delete flow
# ("watched" comes from older clients), so anything unknown is just "handled".
_STATUS_LABELS = {"sequel": "Сиквел", "delete": "Удалён"}
STATUS_OPEN = "Ожидает"
STATUS_DONE = "Обработано"

CSV_HEADER = ("Дата", "Категория", "Название", "Статус", "Новое название")
# Semicolon-separated: that is what Excel expects in Russian and most European
# locales, and Google Sheets / LibreOffice detect it on their own. The BOM makes
# Excel read the file as UTF-8 instead of mangling the Cyrillic.
CSV_DELIMITER = ";"
CSV_BOM = "\ufeff"


def status_label(resolved_type: str | None) -> str:
    if not resolved_type:
        return STATUS_OPEN
    return _STATUS_LABELS.get(resolved_type, STATUS_DONE)


def format_timestamp(timestamp: float, tz_offset_minutes: int = 0) -> str:
    """Epoch seconds as 'YYYY-MM-DD HH:MM:SS' in the viewer's own time zone
    (the browser passes its offset; without one it is UTC)."""
    tz = timezone(timedelta(minutes=tz_offset_minutes))
    return datetime.fromtimestamp(timestamp, tz).strftime("%Y-%m-%d %H:%M:%S")


def to_csv(items: list[dict[str, Any]], tz_offset_minutes: int = 0) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=CSV_DELIMITER, lineterminator="\r\n")
    writer.writerow(CSV_HEADER)
    for e in items:
        writer.writerow((
            format_timestamp(e["timestamp"], tz_offset_minutes),
            CATEGORY_SHORT_LABELS.get(e["category"], e["category"]),
            _spreadsheet_safe(e["title"]),
            status_label(e.get("resolved_type")),
            _spreadsheet_safe(e.get("resolved_new_title") or ""),
        ))
    return CSV_BOM + buf.getvalue()


def to_json(items: list[dict[str, Any]], tz_offset_minutes: int = 0) -> str:
    return json.dumps(
        [
            {
                "date": format_timestamp(e["timestamp"], tz_offset_minutes),
                "timestamp": e["timestamp"],
                "category": e["category"],
                "title": e["title"],
                "status": e.get("resolved_type") or "open",
                "new_title": e.get("resolved_new_title"),
            }
            for e in items
        ],
        ensure_ascii=False,
        indent=2,
    )


def _spreadsheet_safe(value: str) -> str:
    """A title that starts with = + - or @ would be run as a formula when the
    file is opened in Excel / Sheets; a leading apostrophe keeps it as text."""
    return "'" + value if value[:1] in ("=", "+", "-", "@") else value
