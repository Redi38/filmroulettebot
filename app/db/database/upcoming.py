"""Thin convenience wrappers over the generic item CRUD, scoped to the
upcoming_movies table."""
from __future__ import annotations

from .connection import check_table, conn, retry_on_lock
from .items import (
    add_item,
    delete_item,
    delete_item_by_id,
    get_items,
    get_items_with_ids,
    insert_item,
    item_exists_other_id,
    rename_item_by_id,
)


async def get_upcoming_movies() -> list[str]:
    return await get_items("upcoming_movies")


async def get_upcoming_movies_with_ids(*, with_added_at: bool = False) -> list[dict]:
    return await get_items_with_ids("upcoming_movies", with_added_at=with_added_at)


async def add_upcoming_movie(title: str) -> None:
    await add_item("upcoming_movies", title)


async def delete_upcoming_movie(title: str) -> None:
    await delete_item("upcoming_movies", title)


@retry_on_lock
async def move_upcoming_movie(title: str, table: str) -> None:
    """Move a title from the upcoming list to `table` in one transaction, so a
    failure can't leave it in both lists. A title already in `table` is only
    removed from the upcoming list."""
    check_table(table)
    title = title.strip()
    if not title:
        raise ValueError("Title cannot be empty.")
    async with conn() as db:
        try:
            await insert_item(db, table, title)
            await db.execute("DELETE FROM upcoming_movies WHERE title = ?", (title,))
            await db.commit()
        except BaseException:
            # The connection is shared: an uncommitted insert would otherwise
            # be committed by whoever writes next.
            await db.rollback()
            raise


async def delete_upcoming_movie_by_id(item_id: int) -> None:
    await delete_item_by_id("upcoming_movies", item_id)


async def rename_upcoming_movie_by_id(item_id: int, new_title: str) -> bool:
    return await rename_item_by_id("upcoming_movies", item_id, new_title)


async def upcoming_title_taken_by_other(title: str, exclude_id: int) -> bool:
    return await item_exists_other_id("upcoming_movies", title, exclude_id)
