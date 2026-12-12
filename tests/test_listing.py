"""Unit tests for app/web/server/shared/listing.py (no app, DB or network)."""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.web.server.shared.listing import apply_user_state, require_choice, title_key, with_in_list


def items(*titles):
    return [{"title": t, "id": i} for i, t in enumerate(titles)]


def test_title_key_trims_lowercases_and_tolerates_none():
    assert title_key("  Матрица ") == "матрица"
    assert title_key(None) == ""
    assert title_key("") == ""


def test_with_in_list_does_not_mutate_its_input():
    # The listings come from process-wide caches; per-user flags written
    # onto them would leak from one request into the next.
    source = items("A", "B")
    flagged = with_in_list(source, ["a"])
    assert [m["in_list"] for m in flagged] == [True, False]
    assert all("in_list" not in m for m in source)


def test_with_in_list_compares_trimmed_case_insensitive_on_both_sides():
    flagged = with_in_list(items(" Alpha"), ["ALPHA "])
    assert flagged[0]["in_list"] is True


def test_item_without_a_title_is_not_in_list_and_does_not_crash():
    flagged = with_in_list([{"id": 1}, {"title": None}], ["x"])
    assert [m["in_list"] for m in flagged] == [False, False]


def test_apply_user_state_skips_then_flags_then_narrows():
    source = items("A", "B", "C", "D")
    result = apply_user_state(source, own=["b", "c"], skipped=["C"], added="only")
    assert [m["title"] for m in result] == ["B"]
    assert result[0]["in_list"] is True


def test_apply_user_state_hide_and_default():
    source = items("A", "B")
    assert [m["title"] for m in apply_user_state(source, own=["A"], added="hide")] == ["B"]
    assert [m["title"] for m in apply_user_state(source, own=["A"], added="all")] == ["A", "B"]
    assert [m["title"] for m in apply_user_state(source, own=["A"], added="bogus")] == ["A", "B"]


def test_apply_user_state_accepts_generators():
    result = apply_user_state(iter(items("A", "B")), own=(t for t in ["a"]), skipped=(t for t in ["b"]))
    assert [m["title"] for m in result] == ["A"]


def test_require_choice_passes_and_rejects_with_400():
    require_choice("date", ("default", "date"), "order")
    with pytest.raises(HTTPException) as exc:
        require_choice("popularity", ("default", "date"), "order")
    assert exc.value.status_code == 400
    assert exc.value.detail == "Unknown order: 'popularity'"
