"""The one check every inline-button handler needs: the message the button sits
on must still be accessible (Telegram sends a stub for very old ones)."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from aiogram import Router
from aiogram.dispatcher.flags import get_flag
from aiogram.types import CallbackQuery, Message, TelegramObject

# Flag for the rare handler that never touches call.message.
ANY_MESSAGE = "any_message"

if TYPE_CHECKING:
    class MessageCallback(CallbackQuery):
        """A CallbackQuery whose message require_message() has already checked."""

        message: Message
else:
    MessageCallback = CallbackQuery


async def _skip_inaccessible(
    handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
    event: TelegramObject,
    data: dict[str, Any],
) -> Any:
    if (
        isinstance(event, CallbackQuery)
        and not isinstance(event.message, Message)
        and not get_flag(data, ANY_MESSAGE)
    ):
        return None
    return await handler(event, data)


def require_message(router: Router) -> None:
    """Drop button presses on inaccessible messages before `router`'s handlers."""
    router.callback_query.middleware(_skip_inaccessible)
