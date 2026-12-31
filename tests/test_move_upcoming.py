import pytest

from app.db.database import (
    add_item,
    add_upcoming_movie,
    get_items,
    get_recent_history,
    get_upcoming_movies,
    move_upcoming_movie,
    save_history,
)
from app.db.database.connection import conn


async def test_move_upcoming_movie(initialized_db):
    await add_upcoming_movie("Дюна")
    await move_upcoming_movie("Дюна", "movies")
    assert await get_items("movies") == ["Дюна"]
    assert await get_upcoming_movies() == []


async def test_move_of_a_title_already_in_the_list_only_clears_upcoming(initialized_db):
    await add_item("movies", "Дюна")
    await add_upcoming_movie("дюна")
    await move_upcoming_movie("дюна", "movies")
    assert await get_items("movies") == ["Дюна"]
    assert await get_upcoming_movies() == []


async def test_failed_move_changes_nothing(initialized_db):
    await add_upcoming_movie("Дюна")
    async with conn() as db:
        await db.execute(
            "CREATE TRIGGER no_delete BEFORE DELETE ON upcoming_movies BEGIN SELECT RAISE(ABORT, 'no'); END"
        )
        await db.commit()
    with pytest.raises(Exception, match="no"):
        await move_upcoming_movie("Дюна", "movies")
    await add_item("series", "Тьма")  # the next commit must not flush the failed insert
    assert await get_items("movies") == []
    assert await get_upcoming_movies() == ["Дюна"]


async def test_movies_and_cartoons_share_one_history_limit(initialized_db):
    for cat, title in (("movies", "A"), ("cartoons", "B"), ("series", "C"), ("movies", "D")):
        await save_history(0, cat, title, limit=2)
    assert sorted(e["title"] for e in await get_recent_history()) == ["B", "C", "D"]
