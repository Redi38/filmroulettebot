"""Delete flow: delete menu (paginated) and single-item delete."""
from __future__ import annotations

from aiogram import F
from aiogram.types import CallbackQuery

from app.db.database import delete_item_by_id, get_item_title, get_items_with_ids
from app.keyboards import (
    CAT_RU,
    CODE_TO_CAT,
    DeleteItemCB,
    DeleteMenuCB,
    PageCB,
    delete_list_kb,
    edit_menu_kb,
)
from app.routers.guard import MessageCallback
from app.utils import esc, safe_edit_text

from .common import router


@router.callback_query(DeleteMenuCB.filter())
async def delete_menu(call: MessageCallback, callback_data: DeleteMenuCB) -> None:
    await call.answer()
    cat = CODE_TO_CAT[callback_data.code]
    ru = CAT_RU.get(cat, cat)
    items = await get_items_with_ids(cat)
    if not items:
        await safe_edit_text(call.message, f"❌ Список «<b>{ru}</b>» пуст.", reply_markup=edit_menu_kb(cat))
        return
    await safe_edit_text(call.message, f"🗑 Удалить из «<b>{ru}</b>»:", reply_markup=delete_list_kb(cat, items))


@router.callback_query(PageCB.filter(F.scope.startswith("del_")))
async def delete_list_page(call: MessageCallback, callback_data: PageCB) -> None:
    await call.answer()
    code = callback_data.scope.removeprefix("del_")
    cat = CODE_TO_CAT.get(code)
    if cat is None:
        return
    ru = CAT_RU.get(cat, cat)
    items = await get_items_with_ids(cat)
    if not items:
        await safe_edit_text(call.message, f"❌ Список «<b>{ru}</b>» пуст.", reply_markup=edit_menu_kb(cat))
        return
    await safe_edit_text(
        call.message,
        f"🗑 Удалить из «<b>{ru}</b>»:",
        reply_markup=delete_list_kb(cat, items, page=callback_data.page),
    )


@router.callback_query(DeleteItemCB.filter())
async def delete_item_cb(call: MessageCallback, callback_data: DeleteItemCB) -> None:
    cat = CODE_TO_CAT[callback_data.code]
    ru = CAT_RU.get(cat, cat)
    title = await get_item_title(cat, callback_data.item_id)
    if title is None:
        await call.answer("⚠ Уже удалено. Откройте список заново.", show_alert=True)
        return
    await call.answer()
    await delete_item_by_id(cat, callback_data.item_id)
    items = await get_items_with_ids(cat)
    if items:
        # Остаёмся на той же странице, с которой удаляли — иначе после
        # удаления с 3-й страницы список из 40+ тайтлов всегда прыгал бы
        # обратно на первую.
        await safe_edit_text(
            call.message,
            f"🗑 Удалить из «<b>{ru}</b>»:\n<i>({esc(title)} удалён)</i>",
            reply_markup=delete_list_kb(cat, items, page=callback_data.page),
        )
    else:
        await safe_edit_text(
            call.message,
            f"✅ <b>{esc(title)}</b> удалён. Список «{ru}» теперь пуст.",
            reply_markup=edit_menu_kb(cat),
        )


# Buttons sent before rows were addressed by id carry a list position.
@router.callback_query(F.data.startswith("del:"))
async def outdated_delete_button(call: CallbackQuery) -> None:
    await call.answer("Список устарел, откройте его заново.", show_alert=True)
