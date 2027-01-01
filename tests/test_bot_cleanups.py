"""Bot handlers: card editing, the upcoming list screens and button alerts."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.types import Message

from app.db.database import (
    add_item,
    add_upcoming_movie,
    delete_upcoming_movie,
    get_items,
    get_upcoming_movies,
    get_upcoming_movies_with_ids,
)
from app.keyboards import (
    DELETE_PAGE_SIZE,
    DeleteItemCB,
    PageCB,
    UpcomingCheckMoveCB,
    UpcomingCheckMoveToCB,
    UpcomingDeleteOneCB,
    UpcomingMoveTargetCB,
    UpcomingSelectCB,
    upcoming_list_kb,
)
from app.routers.roulette import delete
from app.routers.upcoming import check, common, listing, move
from app.utils import safe_edit_any


@pytest.fixture(autouse=True)
def _reset_bot_state():
    common._check_cache.clear()


def _message(**media):
    msg = MagicMock(spec=Message)
    msg.chat = SimpleNamespace(id=1)
    msg.message_id = 10
    for kind in ("photo", "document", "video", "animation"):
        setattr(msg, kind, media.get(kind))
    msg.edit_text = AsyncMock()
    msg.edit_caption = AsyncMock()
    msg.answer = AsyncMock()
    return msg


def _call():
    return SimpleNamespace(message=_message(), answer=AsyncMock(), from_user=SimpleNamespace(id=1))


def _buttons(markup):
    return [button.callback_data for row in markup.inline_keyboard for button in row]


async def _seed(count: int) -> None:
    for i in range(count):
        await add_upcoming_movie(f"Film {i:03d}")


@pytest.mark.parametrize("kind", ["photo", "document", "video", "animation"])
async def test_safe_edit_any_edits_caption_of_media(kind):
    msg = _message(**{kind: object()})
    await safe_edit_any(msg, "text")
    msg.edit_caption.assert_awaited_once_with(caption="text", reply_markup=None)
    msg.edit_text.assert_not_awaited()


async def test_safe_edit_any_edits_text_message():
    msg = _message()
    await safe_edit_any(msg, "text")
    msg.edit_text.assert_awaited_once_with("text", reply_markup=None)
    msg.edit_caption.assert_not_awaited()


def test_move_list_is_paginated_with_absolute_indexes():
    items = [{"id": 100 + i, "title": f"Film {i}"} for i in range(DELETE_PAGE_SIZE * 4)]
    markup = upcoming_list_kb(items, page=2)
    data = _buttons(markup)
    assert len(data) < 100
    assert data[0] == UpcomingSelectCB(item_id=100 + DELETE_PAGE_SIZE).pack()
    assert PageCB(scope="upmove", page=3).pack() in data


async def test_move_back_returns_to_the_same_page(initialized_db):
    await _seed(DELETE_PAGE_SIZE + 5)
    call = _call()
    await move.up_select_title(call, UpcomingSelectCB(item_id=DELETE_PAGE_SIZE + 2))
    markup = call.message.edit_text.await_args.kwargs["reply_markup"]
    assert PageCB(scope="upmove", page=2).pack() in _buttons(markup)


async def test_add_shows_last_page_and_fits_one_message(initialized_db):
    await _seed(400)
    msg = _message()
    msg.text, msg.bot = "Brand new", None
    state = SimpleNamespace(get_data=AsyncMock(return_value={}), clear=AsyncMock())
    await listing.handle_pending_upcoming_add(msg, state)
    text = msg.answer.await_args.args[0]
    assert len(await get_upcoming_movies()) == 401
    assert "401. Brand new" in text
    assert "Film 000" not in text
    assert len(text) <= 4096


@pytest.mark.parametrize(
    ("handler", "args"),
    [
        (listing.up_delete_menu, ()),
        (listing.up_delete_one, (UpcomingDeleteOneCB(item_id=5),)),
        (move.up_move, ()),
        (move.up_select_title, (UpcomingSelectCB(item_id=5),)),
        (move.up_move_to, (UpcomingMoveTargetCB(item_id=5, code="m"),)),
        (check.up_check_pick, (UpcomingCheckMoveCB(item_id=5),)),
        (check.up_check_move_to, (UpcomingCheckMoveToCB(item_id=5, code="m"),)),
        (delete.delete_item_cb, (DeleteItemCB(code="m", item_id=5),)),
    ],
)
async def test_error_is_the_only_answer_and_is_an_alert(initialized_db, handler, args):
    call = _call()
    await handler(call, *args)
    call.answer.assert_awaited_once()
    assert call.answer.await_args.kwargs == {"show_alert": True}
    call.message.edit_text.assert_not_awaited()


async def test_successful_press_is_answered_once(initialized_db):
    await _seed(2)
    call = _call()
    await listing.up_delete_one(call, UpcomingDeleteOneCB(item_id=1))
    call.answer.assert_awaited_once_with()
    assert await get_upcoming_movies() == ["Film 001"]


async def test_delete_button_hits_its_own_row_after_the_list_changed(initialized_db):
    await _seed(3)
    target = (await get_upcoming_movies_with_ids())[1]
    await delete_upcoming_movie("Film 000")  # e.g. from the web page
    await listing.up_delete_one(_call(), UpcomingDeleteOneCB(item_id=target["id"]))
    assert await get_upcoming_movies() == ["Film 002"]


async def test_category_delete_button_uses_the_row_id(initialized_db):
    for title in ("A", "B", "C"):
        await add_item("movies", title)
    await delete.delete_item_cb(_call(), DeleteItemCB(code="m", item_id=2))
    await delete.delete_item_cb(_call(), DeleteItemCB(code="m", item_id=2))  # second press: no-op
    assert await get_items("movies") == ["A", "C"]


async def test_move_target_button_keeps_its_own_title(initialized_db):
    await _seed(2)
    await move.up_select_title(_call(), UpcomingSelectCB(item_id=1))
    await move.up_select_title(_call(), UpcomingSelectCB(item_id=2))
    await move.up_move_to(_call(), UpcomingMoveTargetCB(item_id=1, code="m"))
    assert await get_items("movies") == ["Film 000"]
    assert await get_upcoming_movies() == ["Film 001"]
