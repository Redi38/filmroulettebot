#!/usr/bin/env python3
"""Regenerate the roulette screenshots in docs/screenshots/.

Serves the built frontend straight from disk and answers every /api call with
canned data, so it needs no database, no TMDb key and no network. The cards
therefore show titles instead of posters; for poster screenshots take them from
a real instance instead.

    pip install playwright && playwright install chromium
    npm run build
    python scripts/capture_screenshots.py            # all shots
    python scripts/capture_screenshots.py strip      # only the ones named
"""
from __future__ import annotations

import asyncio
import json
import mimetypes
import sys
from pathlib import Path

from playwright.async_api import Route, async_playwright

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "app" / "web" / "static"
OUT = ROOT / "docs" / "screenshots"
ORIGIN = "http://shots.local"

TITLES = [
    "Побег из Шоушенка", "Крёстный отец", "Тёмный рыцарь", "Список Шиндлера",
    "Криминальное чтиво", "Форрест Гамп", "Начало", "Бойцовский клуб",
    "Матрица", "Властелин колец", "Интерстеллар", "Назад в будущее",
    "Леон", "Достучаться до небес", "Гладиатор", "Прибытие",
    "Зелёная миля", "Престиж", "Остров проклятых", "Джанго освобождённый",
    "Мальчишник в Вегасе", "Жизнь прекрасна", "Волк с Уолл-стрит", "Субстанция",
]
CATEGORIES = {"movies": "🎬 Фильмы", "cartoons": "🎥 Мульты", "series": "📺 Сериалы",
              "marvel": "🦇 Marvel", "dc": "🕷 DC"}
WINNER = 7  # "Бойцовский клуб"
CARD = {
    "title": TITLES[WINNER], "original_title": TITLES[WINNER], "category": "movies",
    "rating": "8.4", "release_date": "1999-10-15", "runtime": 139,
    "genres": "драма, триллер, комедия", "actors": "Эдвард Нортон, Брэд Питт, Хелена Бонем Картер",
    "overview": "Сотрудник страховой компании страдает бессонницей и находит выход в клубе "
                "бойцов, который основал вместе с загадочным торговцем мылом.",
    "watch_link": "https://example.com/watch",
}


def api(url: str, weighted: bool) -> dict:
    n = len(TITLES)
    weights = list(range(n, 0, -1)) if weighted else [1] * n
    pool = {"wheel_pool": TITLES, "wheel_weights": weights, "wheel_posters": [None] * n}
    if "/random-spin" in url or url.endswith("/spin"):
        return {**CARD, **pool, "wheel_winner_index": WINNER}
    if "wheel-preview" in url:
        return pool
    if "/api/categories" in url:
        return {c: {"short_label": label, "count": 11} for c, label in CATEGORIES.items()}
    return {}


async def run(only: set[str]) -> None:
    index = (WEB / "index.html").read_text(encoding="utf-8")
    for key in ("CSS_BUNDLE_VERSION", "JS_BUNDLE_VERSION"):
        index = index.replace("{{%s}}" % key, "1")
    index = index.replace("{{INLINE_CONSTANTS_JS}}", "")

    async with async_playwright() as p:
        browser = await p.chromium.launch()

        async def shot(name: str, *, width: int, height: int, settings: dict[str, str], spin: bool = False) -> None:
            if only and name not in only:
                return
            ctx = await browser.new_context(viewport={"width": width, "height": height}, locale="ru-RU")
            await ctx.add_init_script("".join(f"localStorage.setItem('{k}','{v}');" for k, v in settings.items()))
            page = await ctx.new_page()
            weighted = settings.get("filmroulette_weighted_spin") == "1"

            async def handle(route: Route) -> None:
                url = route.request.url
                path = url.removeprefix(ORIGIN).split("?")[0]
                if path.startswith("/api/"):
                    await route.fulfill(content_type="application/json", body=json.dumps(api(url, weighted)))
                elif path.startswith("/static/"):
                    f = WEB / path.removeprefix("/static/")
                    ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                    await route.fulfill(body=f.read_bytes(), content_type=ctype)
                else:
                    await route.fulfill(body=index, content_type="text/html")

            await page.route(f"{ORIGIN}/**", handle)
            await page.goto(f"{ORIGIN}/?season=off#/spin/random")  # season=off: no New Year theme in December
            await page.wait_for_timeout(2500)
            if spin:
                await page.evaluate("document.getElementById('spin-btn').click()")
                await page.wait_for_selector(".strip-holder--won, .wheel-done", timeout=20000)
                await page.wait_for_timeout(1800)
            OUT.mkdir(parents=True, exist_ok=True)
            target = OUT / f"{name}.jpg"
            await page.screenshot(path=target, type="jpeg", quality=86)
            print("wrote", target.relative_to(ROOT))
            await ctx.close()

        base = {"filmroulette_spin_mode": "strip", "filmroulette_spin_speed": "2",
                "filmroulette_auto_watch_enabled": "0"}
        weighted = {**base, "filmroulette_weighted_spin": "1"}
        await shot("spin-strip", width=1280, height=800, settings=weighted)
        await shot("spin-strip-result", width=1280, height=1000, settings=weighted, spin=True)
        await browser.close()


if __name__ == "__main__":
    asyncio.run(run(set(sys.argv[1:])))
