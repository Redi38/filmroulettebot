"""Move-to-category flow: pick a title from the upcoming list, then a target category."""
from __future__ import annotations

from aiogram import F
from aiogram.types import Message

from app.db.database import get_item_title, get_upcoming_movies_with_ids, move_upcoming_movie
from app.keyboards import (
    CAT_RU,
    CODE_TO_CAT,
    DELETE_PAGE_SIZE,
    BackMainCB,
    PageCB,
    UpcomingMoveCB,
    UpcomingMoveTargetCB,
    UpcomingSelectCB,
    upcoming_list_kb,
    upcoming_menu_kb,
    upcoming_targets_kb,
)
from app.routers.guard import MessageCallback
from app.utils import esc, safe_edit_text

from .common import router


@router.callback_query(UpcomingMoveCB.filter(F.action == "move"))
async def up_move(call: MessageCallback) -> None:
    items = await get_upcoming_movies_with_ids()
    if not items:
        await call.answer("❌ Нет ожидаемых фильмов.", show_alert=True)
    else:
        await call.answer()
        await safe_edit_text(call.message, "📤 Выберите фильм для переноса:", reply_markup=upcoming_list_kb(items))


@router.callback_query(UpcomingSelectCB.filter())
async def up_select_title(call: MessageCallback, callback_data: UpcomingSelectCB) -> None:
    items = await get_upcoming_movies_with_ids()
    index = next((i for i, item in enumerate(items) if item["id"] == callback_data.item_id), None)
    if index is None:
        await call.answer("⚠ Этого фильма уже нет в списке.", show_alert=True)
        return
    await call.answer()
    await safe_edit_text(
        call.message,
        f"📤 Куда перенести <b>{esc(items[index]['title'])}</b>?",
        reply_markup=upcoming_targets_kb(callback_data.item_id, back_page=index // DELETE_PAGE_SIZE + 1),
    )


@router.callback_query(UpcomingMoveTargetCB.filter())
async def up_move_to(call: MessageCallback, callback_data: UpcomingMoveTargetCB) -> None:
    target_cat = CODE_TO_CAT[callback_data.code]
    ru = CAT_RU.get(target_cat, target_cat)
    title = await get_item_title("upcoming_movies", callback_data.item_id)
    if title is None:
        await call.answer("⚠ Этого фильма уже нет в списке.", show_alert=True)
        return
    await call.answer()
    await move_upcoming_movie(title, target_cat)
    await safe_edit_text(call.message, f"✅ <b>{esc(title)}</b> перенесён в {ru}.", reply_markup=upcoming_menu_kb())


@router.callback_query(PageCB.filter(F.scope == "upmove"))
async def up_move_page(call: MessageCallback, callback_data: PageCB) -> None:
    await call.answer()
    await _show_move_list(call.message, callback_data.page)


# Messages sent before the move list was paginated still carry this button.
@router.callback_query(BackMainCB.filter(F.target == "upsel"))
async def up_back_to_titles(call: MessageCallback) -> None:
    await call.answer()
    await _show_move_list(call.message)


async def _show_move_list(message: Message, page: int = 1) -> None:
    items = await get_upcoming_movies_with_ids()
    if items:
        await safe_edit_text(message, "📤 Выберите фильм для переноса:", reply_markup=upcoming_list_kb(items, page))
    else:
        await safe_edit_text(message, "❌ Нет ожидаемых фильмов.", reply_markup=upcoming_menu_kb())
