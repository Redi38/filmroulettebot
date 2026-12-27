"""Button presses on inaccessible messages are dropped before the handler."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from aiogram import Router
from aiogram.types import CallbackQuery, InaccessibleMessage, Message

from app.routers import dc_marvel, roulette, upcoming
from app.routers.guard import ANY_MESSAGE, require_message


@pytest.mark.parametrize(
    ("message_type", "flags", "handled"),
    [
        (Message, {}, True),
        (InaccessibleMessage, {}, False),
        (InaccessibleMessage, {ANY_MESSAGE: True}, True),
    ],
)
async def test_guard(message_type, flags, handled):
    router, seen = Router(), []
    require_message(router)

    async def handler(call):
        seen.append(call)

    router.callback_query.register(handler, flags=flags)
    call = MagicMock(spec=CallbackQuery)
    call.message = MagicMock(spec=message_type)
    await router.propagate_event("callback_query", call)
    assert bool(seen) is handled


@pytest.mark.parametrize("module", [dc_marvel, roulette, upcoming])
def test_every_router_with_buttons_is_guarded(module):
    assert list(module.router.callback_query.middleware)
