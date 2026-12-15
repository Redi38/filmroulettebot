"""The Telegram bot's two per-user cooldowns: the roulette roll button and
the upcoming "check released" button. Time is faked; every test uses fresh
user ids so none of them depends on (or has to reset) module state."""
from __future__ import annotations

import itertools
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.types import Message

from app.routers.roulette import common as roulette_common
from app.routers.upcoming import check, common

_user_ids = itertools.count(50_000)


@pytest.fixture
def user_id():
    return next(_user_ids)


@pytest.fixture
def clock(monkeypatch):
    """Controllable time.monotonic(), starting well past any cooldown."""
    now = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])

    def advance(seconds: float) -> None:
        now[0] += seconds

    return advance


class TestRollCooldown:
    cooldown = roulette_common.ROLL_COOLDOWN

    def test_first_roll_is_free(self, user_id, clock):
        assert roulette_common._roll_on_cooldown(user_id) == 0.0

    def test_second_roll_is_refused_with_the_time_left(self, user_id, clock):
        roulette_common._roll_on_cooldown(user_id)
        clock(0.5)
        assert roulette_common._roll_on_cooldown(user_id) == pytest.approx(self.cooldown - 0.5)

    def test_allowed_again_once_the_window_has_passed(self, user_id, clock):
        roulette_common._roll_on_cooldown(user_id)
        clock(self.cooldown)  # exactly elapsed: no longer cooling down
        assert roulette_common._roll_on_cooldown(user_id) == 0.0

    def test_a_refused_tap_does_not_push_the_window_forward(self, user_id, clock):
        roulette_common._roll_on_cooldown(user_id)
        clock(1.0)
        assert roulette_common._roll_on_cooldown(user_id) > 0  # refused, must not restart the clock
        clock(self.cooldown - 1.0)  # now exactly one cooldown after the *first* roll
        assert roulette_common._roll_on_cooldown(user_id) == 0.0

    def test_a_successful_roll_starts_a_new_window(self, user_id, clock):
        roulette_common._roll_on_cooldown(user_id)
        clock(self.cooldown)
        roulette_common._roll_on_cooldown(user_id)
        assert roulette_common._roll_on_cooldown(user_id) == pytest.approx(self.cooldown)

    def test_users_are_independent(self, user_id, clock):
        other = next(_user_ids)
        roulette_common._roll_on_cooldown(user_id)
        assert roulette_common._roll_on_cooldown(other) == 0.0


def _call(user_id):
    message = MagicMock(spec=Message)
    message.chat = SimpleNamespace(id=1)
    return SimpleNamespace(message=message, answer=AsyncMock(), from_user=SimpleNamespace(id=user_id))


@pytest.fixture
def check_flow(monkeypatch):
    edits = AsyncMock()

    async def fake_text_and_kb(chat_id):
        return "result", None

    monkeypatch.setattr(check, "safe_edit_text", edits)
    monkeypatch.setattr(check, "_check_text_and_kb", fake_text_and_kb)
    return edits


class TestUpcomingCheckCooldown:
    cooldown = common.CHECK_COOLDOWN

    async def test_first_check_runs(self, user_id, clock, check_flow):
        call = _call(user_id)
        await check.up_check(call)
        call.answer.assert_awaited_once_with()
        assert check_flow.await_count == 2  # "checking…" then the result

    async def test_a_repeat_is_refused_with_an_alert_showing_the_seconds_left(self, user_id, clock, check_flow):
        await check.up_check(_call(user_id))
        check_flow.reset_mock()
        clock(10)
        again = _call(user_id)
        await check.up_check(again)
        again.answer.assert_awaited_once_with(
            f"⏱ Подождите {self.cooldown - 10} сек. перед повторной проверкой.", show_alert=True
        )
        check_flow.assert_not_awaited()

    async def test_runs_again_after_the_window(self, user_id, clock, check_flow):
        await check.up_check(_call(user_id))
        check_flow.reset_mock()
        clock(self.cooldown)
        await check.up_check(_call(user_id))
        assert check_flow.await_count == 2

    async def test_a_refused_tap_does_not_push_the_window_forward(self, user_id, clock, check_flow):
        await check.up_check(_call(user_id))
        clock(self.cooldown - 1)
        await check.up_check(_call(user_id))  # refused
        check_flow.reset_mock()
        clock(2)  # past the window measured from the first check
        await check.up_check(_call(user_id))
        assert check_flow.await_count == 2

    async def test_users_are_independent(self, user_id, clock, check_flow):
        await check.up_check(_call(user_id))
        check_flow.reset_mock()
        await check.up_check(_call(next(_user_ids)))
        assert check_flow.await_count == 2
