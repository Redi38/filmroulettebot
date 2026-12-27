"""Shared router instance, in-memory state, and small helpers used by
list.py / move.py / check.py.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from aiogram import Router
from aiogram.types import InlineKeyboardMarkup

from app.db.database import get_upcoming_movies
from app.inmem import BoundedDict, Cooldown
from app.keyboards import DELETE_PAGE_SIZE, pagination_row, upcoming_menu_kb
from app.routers.guard import require_message
from app.utils import render_paginated_list

logger = logging.getLogger(__name__)
router = Router()
require_message(router)

_up_sel_title: BoundedDict[int, str] = BoundedDict()
_check_cache: BoundedDict[int, list[dict[str, Any]]] = BoundedDict()

CHECK_COOLDOWN = 60  # seconds
_check_cooldown: Cooldown[int] = Cooldown(CHECK_COOLDOWN)


async def _render_menu(page: int = 1) -> tuple[str, InlineKeyboardMarkup]:
    """One page of the upcoming list with the menu under it. An out-of-range
    page is clamped, so a very large number means "the last page"."""
    items = await get_upcoming_movies()
    body, page, total_pages = render_paginated_list(items, page, page_size=DELETE_PAGE_SIZE)
    row = pagination_row("up", page, total_pages)
    return f"<b>🎬 Ожидаемые фильмы:</b>\n\n{body}", upcoming_menu_kb(row)


def _fmt_date(date_str: str) -> str:
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").strftime("%d.%m.%Y")
    except ValueError:
        return date_str


def _days_label(days_ago: int) -> str:
    if days_ago > 0:
        return f"{days_ago} дн. назад"
    if days_ago == 0:
        return "сегодня"
    return f"через {-days_ago} дн."
