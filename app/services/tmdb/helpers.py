"""Small, dependency-free helpers shared by the movie/series/studio
modules: picking the right search result, formatting poster/genre/actor
fields, and normalizing raw TMDb result lists."""
from __future__ import annotations

from typing import Any

from app.services.titles import norm_title


def best_match(results: list[dict[str, Any]], query: str, title_field: str = "title") -> dict[str, Any] | None:
    """Pick the most likely correct result instead of blindly trusting results[0].

    TMDb sorts search results by its own relevance score, which is often just
    popularity — a well-known remake or a same-named low-effort title can
    outrank the film the user actually meant. We prefer an exact
    case-insensitive title match (ties broken by popularity), and only fall
    back to "most popular of all results" when nothing matches exactly.
    """
    if not results:
        return None
    q = norm_title(query)

    def _titles(r: dict[str, Any]) -> set[str]:
        alt = title_field.replace("title", "original_title") if "title" in title_field else "original_name"
        return {norm_title(r.get(title_field)), norm_title(r.get(alt))}

    exact = [r for r in results if q in _titles(r)]
    pool = exact or results
    return max(pool, key=lambda r: r.get("popularity") or 0)


def imdb_id(details: dict) -> str | None:
    """IMDb id from a details payload: top-level for movies, under
    external_ids for tv."""
    return details.get("imdb_id") or (details.get("external_ids") or {}).get("imdb_id") or None


def best_trailer_url(videos: dict) -> str | None:
    results = videos.get("results") or []
    youtube = [v for v in results if v.get("site") == "YouTube"]
    trailers = [v for v in youtube if v.get("type") == "Trailer"]
    pick = next((v for v in trailers if v.get("official")), None) or (trailers[0] if trailers else None)
    if not pick:
        teasers = [v for v in youtube if v.get("type") == "Teaser"]
        pick = teasers[0] if teasers else None
    return f"https://www.youtube.com/watch?v={pick['key']}" if pick else None


# TMDb image sizes actually used in the app, picked to match how big the
# <img> is ever rendered — not w500 everywhere, which used to ship a
# full-size poster into a 46x68px showcase row.
#   w185 — list/showcase rows (list-row-poster, showcase-poster,
#          add-search-poster: all well under 150px wide)
#   w500 — only the large result/info card (.poster, ~280px wide)
POSTER_ROW = "w185"
POSTER_LARGE = "w500"


def poster(obj: dict, size: str = POSTER_LARGE) -> str | None:
    path = obj.get("poster_path")
    return f"https://image.tmdb.org/t/p/{size}{path}" if path else None


def genres(details: dict) -> str:
    return ", ".join(g["name"] for g in details.get("genres", [])) or "—"


def actors(credits: dict) -> str:
    return ", ".join(a["name"] for a in credits.get("cast", [])[:3]) or "—"


def info_card(source: dict, details: dict, credits: dict, is_series: bool) -> dict[str, Any]:
    """The info card for one title. `source` supplies the title, overview, date,
    rating and poster: a search hit, or the details payload itself. Genres,
    IMDb id and length always come from `details`, actors from `credits`."""
    card: dict[str, Any] = {
        "title": source.get("name" if is_series else "title"),
        "overview": source.get("overview") or "Описание недоступно.",
        "release_date": source.get("first_air_date" if is_series else "release_date") or "—",
        "rating": round(source["vote_average"], 1) if source.get("vote_average") else "—",
        "poster_url": poster(source, POSTER_LARGE),
        "genres": genres(details),
        "actors": actors(credits),
        "imdb_id": imdb_id(details),
    }
    if is_series:
        card["seasons"] = details.get("number_of_seasons") or "—"
        card["episodes"] = details.get("number_of_episodes") or "—"
    else:
        card["runtime"] = details.get("runtime") or "—"
    return card


def format_movie_results(results: list[dict]) -> list[dict[str, Any]]:
    """Normalize a raw TMDb movie result list into the shape the web/bot
    layers expect, deduplicating by id and dropping undated entries."""
    seen: set[int] = set()
    out: list[dict[str, Any]] = []
    for m in results:
        mid = m.get("id")
        if mid is not None:
            if mid in seen:
                continue
            seen.add(mid)
        if not m.get("release_date"):
            continue
        out.append({
            "id": mid,
            "title": m.get("title"),
            "original_title": m.get("original_title") or "",
            "release_date": m.get("release_date") or "",
            "poster_url": poster(m, POSTER_ROW),
            "overview": m.get("overview") or "",
            "rating": round(m["vote_average"], 1) if m.get("vote_average") else "—",
            "is_series": False,
        })
    return out


def format_search_suggestions(results: list[dict], is_series: bool) -> list[dict[str, Any]]:
    """Lightweight normalization for search-as-you-add suggestions: just
    enough to render a picker row (id, canonical title, year, poster) —
    deliberately not the full format_movie_results/get_*_info shape, since
    callers here don't need overview/genres/actors."""
    title_field = "name" if is_series else "title"
    date_field = "first_air_date" if is_series else "release_date"
    seen: set[int] = set()
    out: list[dict[str, Any]] = []
    for r in results:
        rid = r.get("id")
        if rid is None or rid in seen:
            continue
        seen.add(rid)
        title = r.get(title_field)
        if not title:
            continue
        out.append({
            "tmdb_id": rid,
            "title": title,
            "year": (r.get(date_field) or "")[:4],
            "poster_url": poster(r, POSTER_ROW),
            "is_series": is_series,
        })
        if len(out) >= 6:
            break
    return out
