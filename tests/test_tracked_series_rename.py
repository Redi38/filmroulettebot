"""Renaming a tracked series: a change of letter case only must go through."""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.db.database import add_item, get_items
from app.web.server.routes.tracked_series import api_tracked_series_rename
from app.web.server.shared.bodies import RenameBody


@pytest.mark.parametrize(("old", "new"), [("dark", "Dark"), ("тьма", "Тьма")])
async def test_case_only_rename(initialized_db, old, new):
    await add_item("tracked_series", old)
    await api_tracked_series_rename(RenameBody(old_title=old, new_title=new))
    assert await get_items("tracked_series") == [new]


async def test_rename_onto_another_series_is_still_refused(initialized_db):
    await add_item("tracked_series", "Dark")
    await add_item("tracked_series", "Lost")
    with pytest.raises(HTTPException) as error:
        await api_tracked_series_rename(RenameBody(old_title="Lost", new_title="DARK"))
    assert error.value.status_code == 409
    assert await get_items("tracked_series") == ["Dark", "Lost"]
