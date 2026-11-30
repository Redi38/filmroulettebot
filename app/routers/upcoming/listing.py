"""Upcoming list: /upcoming, /add_upcoming, delete flow (paginated), nav back."""
from __future__ import annotations

import sys

from aiogram import F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.db.database import (
    add_upcoming_movie,
    delete_upcoming_movie,
    get_upcoming_movies,
    item_exists,
)
from app.keyboards import (
    BackMainCB,
    CancelAddCB,
    PageCB,
    UpcomingAddCB,
    UpcomingDeleteOneCB,
    UpcomingMoveCB,
    cancel_add_kb,
    upcoming_delete_kb,
    upcoming_menu_kb,
)
from app.states import UpcomingStates
from app.utils import esc, safe_edit_text

from .common import _render_menu, logger, router


@router.message(Command("upcoming"))
async def upcoming_cmd(msg: Message, state: FSMContext) -> None:
    await state.clear()
    text, kb = await _render_menu()
    await msg.answer(text, reply_markup=kb)


@router.message(Command("add_upcoming"))
async def add_upcoming_cmd(msg: Message) -> None:
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        await msg.answer("⚠ Использование: /add_upcoming Название фильма")
        return
    title = parts[1].strip()

    if await item_exists("upcoming_movies", title):
        await msg.answer(f"⚠ «{esc(title)}» уже в списке ожидаемых.")
        return

    await add_upcoming_movie(title)
    await msg.answer(f"✅ <b>{esc(title)}</b> добавлен в ожидаемые.")


@router.callback_query(UpcomingMoveCB.filter(F.action == "del"))
async def up_delete_menu(call: CallbackQuery) -> None:
    if not isinstance(call.message, Message):
        return
    items = await get_upcoming_movies()
    if not items:
        await call.answer("❌ Нет ожидаемых фильмов.", show_alert=True)
        return
    await call.answer()
    await safe_edit_text(call.message, "🗑 Удалить из ожидаемых:", reply_markup=upcoming_delete_kb(items))


@router.callback_query(UpcomingAddCB.filter())
async def up_add_start(call: CallbackQuery, state: FSMContext) -> None:
    if not isinstance(call.message, Message):
        return
    await call.answer()
    await state.set_state(UpcomingStates.waiting_title)
    await safe_edit_text(call.message,
        "✏️ Введите название фильма для добавления в ожидаемые:",
        reply_markup=cancel_add_kb(),
    )
    await state.update_data(prompt_msg_id=call.message.message_id, prompt_chat_id=call.message.chat.id)


@router.callback_query(CancelAddCB.filter(F.code == ""))
async def cancel_upcoming_add(call: CallbackQuery, state: FSMContext) -> None:
    if not isinstance(call.message, Message):
        return
    await call.answer()
    await state.clear()
    text, kb = await _render_menu()
    await safe_edit_text(call.message, text, reply_markup=kb)


@router.callback_query(UpcomingDeleteOneCB.filter())
async def up_delete_one(call: CallbackQuery, callback_data: UpcomingDeleteOneCB) -> None:
    if not isinstance(call.message, Message):
        return
    items = await get_upcoming_movies()
    if not (0 <= callback_data.idx < len(items)):
        await call.answer("Ошибка выбора.", show_alert=True)
        return
    await call.answer()
    title = items[callback_data.idx]
    await delete_upcoming_movie(title)

    items = await get_upcoming_movies()
    if items:
        await safe_edit_text(call.message,
            f"🗑 <b>{esc(title)}</b> удалён.\n\nУдалить ещё:",
            reply_markup=upcoming_delete_kb(items, page=callback_data.page)
        )
    else:
        await safe_edit_text(call.message, "Список ожидаемых пуст.", reply_markup=upcoming_menu_kb())


@router.callback_query(PageCB.filter(F.scope == "updel"))
async def up_delete_page(call: CallbackQuery, callback_data: PageCB) -> None:
    if not isinstance(call.message, Message):
        return
    await call.answer()
    items = await get_upcoming_movies()
    if not items:
        await safe_edit_text(call.message, "Список ожидаемых пуст.", reply_markup=upcoming_menu_kb())
        return
    await safe_edit_text(
        call.message,
        "🗑 Удалить из ожидаемых:",
        reply_markup=upcoming_delete_kb(items, page=callback_data.page),
    )


@router.callback_query(BackMainCB.filter(F.target == "up"))
async def up_back_to_menu(call: CallbackQuery) -> None:
    if not isinstance(call.message, Message):
        return
    await call.answer()
    text, kb = await _render_menu()
    await safe_edit_text(call.message, text, reply_markup=kb)


@router.callback_query(PageCB.filter(F.scope == "up"))
async def up_page(call: CallbackQuery, callback_data: PageCB) -> None:
    if not isinstance(call.message, Message):
        return
    await call.answer()
    text, kb = await _render_menu(callback_data.page)
    await safe_edit_text(call.message, text, reply_markup=kb)


@router.message(UpcomingStates.waiting_title, F.text & ~F.text.startswith("/"))
async def handle_pending_upcoming_add(msg: Message, state: FSMContext) -> None:
    data = await state.get_data()
    prompt_msg_id = data.get("prompt_msg_id")
    prompt_chat_id = data.get("prompt_chat_id")
    await state.clear()

    if prompt_msg_id and prompt_chat_id and msg.bot:
        try:
            await msg.bot.delete_message(prompt_chat_id, prompt_msg_id)
        except TelegramBadRequest as e:
            logger.warning("handle_pending_upcoming_add: failed to delete prompt message: %s", e)

    title = (msg.text or "").strip()
    if not title:
        await msg.answer("❌ Название не может быть пустым.")
        return

    if await item_exists("upcoming_movies", title):
        await msg.answer(f"⚠ «{esc(title)}» уже в списке ожидаемых.", reply_markup=upcoming_menu_kb())
        return

    await add_upcoming_movie(title)
    # New titles go to the end of the list, so show its last page.
    text, kb = await _render_menu(sys.maxsize)
    await msg.answer(f"✅ <b>{esc(title)}</b> добавлен в ожидаемые.\n\n{text}", reply_markup=kb)
