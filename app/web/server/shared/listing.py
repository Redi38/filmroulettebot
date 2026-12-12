"""Helpers for layering the user's own state over a global TMDb listing.

The discovery tabs (Афиша, Премьеры сериалов) and the studio showcase all
show TMDb data that has nothing to do with the user's lists, then decorate
it the same way: hide titles the user skipped, flag the ones already in
their list, optionally narrow by that flag. These helpers are that logic in
one place.

Titles are compared with title_key() on *both* sides, so a stray space or a
different case in the DB never causes a miss.
"""
from __future__ import annotations

from collections.abc import Collection, Iterable
from typing import Any

from fastapi import HTTPException

Item = dict[str, Any]


def title_key(title: str | None) -> str:
    """The form in which titles are compared: trimmed and lower-cased."""
    return (title or "").strip().lower()


def _keys(titles: Iterable[str]) -> set[str]:
    return {title_key(t) for t in titles}


def require_choice(value: str, allowed: Collection[str], label: str) -> None:
    """400 unless `value` is one of `allowed`.

    Query params like `order` or `status` are plain strings (not Literal)
    so a bad value gets the same 400 + readable message the front end has
    always seen, rather than FastAPI's 422 validation payload.
    """
    if value not in allowed:
        raise HTTPException(400, f"Unknown {label}: {value!r}")


def with_in_list(items: Iterable[Item], own_titles: Iterable[str]) -> list[Item]:
    """Copy of `items` with `in_list` set from the user's titles.

    Items are copied rather than mutated: the listings come out of
    process-wide caches, so writing per-user state onto them would leak
    one request's flags into the next.
    """
    own = _keys(own_titles)
    return [{**m, "in_list": title_key(m.get("title")) in own} for m in items]


def apply_user_state(
    items: Iterable[Item],
    *,
    own: Iterable[str],
    skipped: Iterable[str] = (),
    added: str = "all",
) -> list[Item]:
    """Skipped titles out, `in_list` flag on, then the `added` filter.

    `added` is "hide" (drop titles already in the list), "only" (keep just
    those) or anything else for no narrowing — the same leniency the
    endpoints had before this was shared.
    """
    hidden = _keys(skipped)
    visible = (m for m in items if title_key(m.get("title")) not in hidden)
    flagged = with_in_list(visible, own)
    if added == "hide":
        return [m for m in flagged if not m["in_list"]]
    if added == "only":
        return [m for m in flagged if m["in_list"]]
    return flagged
