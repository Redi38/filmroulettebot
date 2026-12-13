"""best_match() picks the right TMDb search result for a list title."""
from __future__ import annotations

from app.services.tmdb.helpers import best_match


def r(title, original=None, popularity=1.0, **extra):
    return {"title": title, "original_title": original or title, "popularity": popularity, **extra}


def test_empty_results_give_none():
    assert best_match([], "anything") is None


def test_exact_match_beats_a_more_popular_near_miss():
    results = [r("Менталистка", popularity=90), r("Менталист", popularity=10)]
    assert best_match(results, "Менталист")["title"] == "Менталист"


def test_match_ignores_case_and_surrounding_spaces():
    results = [r("Other", popularity=99), r("The Matrix", popularity=5)]
    assert best_match(results, "  THE MATRIX ")["title"] == "The Matrix"


def test_matches_on_original_title_too():
    results = [r("Побег", original="The Escape", popularity=1), r("Другое", popularity=50)]
    assert best_match(results, "the escape")["title"] == "Побег"


def test_casefold_equivalents_match():
    results = [r("Something Else", popularity=99), r("Straße", popularity=1)]
    assert best_match(results, "STRASSE")["title"] == "Straße"


def test_without_an_exact_match_the_most_popular_wins():
    results = [r("A", popularity=1), r("B", popularity=7), r("C", popularity=3)]
    assert best_match(results, "zzz")["title"] == "B"


def test_a_result_with_a_null_title_does_not_match_the_word_none():
    # str(None) is "None", so a result whose title came back as JSON null
    # used to match a query for the literal title "None".
    results = [{"title": None, "original_title": None, "popularity": 99}, r("None", popularity=1)]
    assert best_match(results, "None")["title"] == "None"


def test_series_results_use_name_fields():
    results = [
        {"name": "Other", "original_name": "Other", "popularity": 9},
        {"name": "Шерлок", "original_name": "Sherlock", "popularity": 1},
    ]
    assert best_match(results, "sherlock", title_field="name")["name"] == "Шерлок"
