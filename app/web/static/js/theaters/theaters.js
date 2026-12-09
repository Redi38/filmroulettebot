import { api, apiPost } from "../core/api.js";
import { createFilterStore } from "../core/filter-store.js";
import { skeletonShowcaseHtml } from "../core/skeleton.js";
import { fadeIn, fadeOut } from "../core/transitions.js";
import { ensureFilterPanel, placeholderHtml } from "../core/utils.js";
import { beginLoad, createLoadGuard, createRevisitTracker, showLoadError, showSkeleton } from "../core/view-load.js";
import { VIEW_LOADERS, showSection } from "../core/views.js";
import { paginationRow } from "../list/list-items.js";
import { groupByDay } from "../showcase/date-filters.js";
import { setDrawerResultCount } from "../showcase/filter-drawer.js";
import { ADDED_OPTIONS, DIGITAL_OPTIONS, SERIES_STATUS_OPTIONS, isGroupedByDay, renderCatalogFilters } from "../showcase/filters.js";
import { showcaseDayGroup, showcaseGroup, showcaseRow } from "../showcase/row.js";

// Both tabs paginate server-side, so unlike the studio showcase their
// filters travel to the API as query params and the response comes back
// already narrowed — filtering a page the server had already cut to size
// would leave the pagination row counting the unfiltered list.

// "Афиша" (global now-playing/upcoming theatrical) and "Премьеры сериалов"
// (global series releases) tabs — both are TMDb discovery data with their
// own pagination and skip-list, rendered via showcaseGroup/showcaseRow.

// The two columns of the "Афиша" tab. `key` doubles as loadTheaters()'s
// trigger when only that column has to be redrawn.
const THEATERS_COLUMNS = [
  {
    key: "now", className: "theaters-col-now", title: "🎬 Сейчас в прокате / вышло",
    itemsField: "now_playing", pageField: "now_playing_page", totalPagesField: "now_playing_total_pages",
    addMode: "now-playing", skipScope: "theaters_now_playing",
  },
  {
    key: "upcoming", className: "theaters-col-upcoming", title: "⏳ Скоро в кино",
    itemsField: "upcoming", pageField: "upcoming_page", totalPagesField: "upcoming_total_pages",
    addMode: "upcoming", skipScope: "theaters_upcoming",
  },
];

const theatersVisit = createRevisitTracker();
const theatersLoads = createLoadGuard();
// Set while a whole-tab load is in flight. A single column redrawn meanwhile
// would leave the other one showing what the interrupted load was replacing.
let theatersFullLoadPending = false;
const theatersPages = {now: 1, upcoming: 1};
const theatersFilters = createFilterStore("filmroulette_theaters_filters", {
  added: "all",
  digital: "all",
  group: "none",
}, {
  allowed: {
    added: ["all", "hide", "only"],
    digital: ["all", "digital", "cinema"],
    group: ["none", "day"],
  },
});

// Unlike everything else on this panel, the "мировой прокат" flag is a
// server-side account setting rather than a local preference, so it keeps
// its own async load/save path and starts as null ("not known yet").
let theatersHideLocalOnly = null;

async function setHideLocalOnly(next) {
  theatersHideLocalOnly = next;
  renderTheatersFilters();
  try {
    await apiPost("/api/settings/hide_local_only_afisha", { value: next });
  } catch (e) {
    theatersHideLocalOnly = !next;
    renderTheatersFilters();
    return;
  }
  resetTheatersPages();
  loadTheaters();
}

function resetTheatersPages() {
  for (const key of Object.keys(theatersPages)) theatersPages[key] = 1;
}

async function ensureTheatersSettingsLoaded() {
  if (theatersHideLocalOnly !== null) return;
  try {
    const data = await api("/api/settings");
    theatersHideLocalOnly = !!(data.hide_local_only_afisha === "1");
  } catch (e) {
    theatersHideLocalOnly = false;
  }
  renderTheatersFilters();
}

function renderTheatersFilters() {
  const panel = ensureFilterPanel("theaters-filters", "theaters-section", "theaters-container",
    { collapseOnDesktop: true });

  renderCatalogFilters(panel, {
    prefix: "theaters",
    store: theatersFilters,
    segments: [["added", "Показывать", ADDED_OPTIONS], ["digital", "Доступность", DIGITAL_OPTIONS]],
    extraToggles: [{
      key: "global-only",
      label: "Только мировой прокат",
      active: !!theatersHideLocalOnly,
      disabled: theatersHideLocalOnly === null,
      onToggle: setHideLocalOnly,
    }],
    extraCount: theatersHideLocalOnly ? 1 : 0,
    // Grouping changes the order the server sorts in (see theatersQuery), so
    // it refetches from page 1 like any other filter rather than just
    // re-rendering what's on screen.
    onChange: () => {
      resetTheatersPages();
      renderTheatersFilters();
      loadTheaters();
    },
  });
  if (theatersHideLocalOnly === null) ensureTheatersSettingsLoaded();
}

function theatersQuery() {
  return [
    `now_playing_page=${theatersPages.now}`,
    `upcoming_page=${theatersPages.upcoming}`,
    `added=${theatersFilters.get("added")}`,
    `hide_local_only=${theatersHideLocalOnly ? 1 : 0}`,
    `digital=${theatersFilters.get("digital")}`,
    `order=${isGroupedByDay(theatersFilters) ? "date" : "default"}`,
  ].join("&");
}

function renderTheatersColumn(col, column, data) {
  const items = data[column.itemsField];
  const reload = () => loadTheaters(column.key);
  col.innerHTML = "";
  col.appendChild(isGroupedByDay(theatersFilters)
    ? showcaseDayGroup(column.title, groupByDay(items), "movies", false, column.addMode, column.skipScope, reload)
    : showcaseGroup(column.title, items, "movies", false, column.addMode, column.skipScope, reload));
  if (data[column.totalPagesField] > 1) {
    col.appendChild(paginationRow(data[column.pageField], data[column.totalPagesField], (p) => {
      theatersPages[column.key] = p;
      reload();
    }));
  }
}

// The column elements in THEATERS_COLUMNS order, or null unless all are on screen.
function findTheatersColumns(container) {
  const cols = THEATERS_COLUMNS.map((c) => container.querySelector(`.${c.className}`));
  return cols.every(Boolean) ? cols : null;
}

function createTheatersColumns(container) {
  container.innerHTML = "";
  return THEATERS_COLUMNS.map((column) => {
    const col = document.createElement("div");
    col.className = `theaters-col ${column.className}`;
    container.appendChild(col);
    return col;
  });
}

// `fromNav` is only true when showSection() calls this on a plain tab
// switch (see VIEW_LOADERS in views.js) — pagination and filter changes
// always pass their own args instead, so they always fetch.
export async function loadTheaters(trigger, fromNav) {
  const container = document.getElementById("theaters-container");
  if (fromNav && theatersVisit.isRecent()) return;
  const isStale = theatersLoads.begin();
  // Past that check, a revisit of an already loaded tab means its data is stale.
  const isFreshView = fromNav || !theatersVisit.hasLoaded();
  renderTheatersFilters();

  if (theatersHideLocalOnly === null) await ensureTheatersSettingsLoaded();
  if (isStale()) return;

  if (isFreshView) {
    showSkeleton(container, THEATERS_COLUMNS
      .map((c) => `<div class="theaters-col ${c.className}">${skeletonShowcaseHtml()}</div>`)
      .join(""));
  }

  const panel = document.getElementById("theaters-filters");
  setDrawerResultCount(panel, null);
  const dataPromise = api(`/api/theaters?${theatersQuery()}`);

  const singleColumnGuess = !theatersFullLoadPending
    && THEATERS_COLUMNS.some((c) => c.key === trigger) && !!findTheatersColumns(container);
  const containerFadeOutPromise = (singleColumnGuess || isFreshView) ? Promise.resolve() : fadeOut(container);
  if (!singleColumnGuess) theatersFullLoadPending = true;

  try {
    const [data] = await Promise.all([dataPromise, containerFadeOutPromise]);
    if (isStale()) return;
    theatersFullLoadPending = false;
    theatersVisit.markLoaded();
    setDrawerResultCount(panel, data.now_playing_total + data.upcoming_total);

    if (THEATERS_COLUMNS.every((c) => !data[c.itemsField].length && data[c.totalPagesField] <= 1)) {
      if (singleColumnGuess) await fadeOut(container);
      if (isStale()) return;
      const filtered = theatersFilters.activeCount() > 0;
      container.innerHTML = placeholderHtml(
        filtered ? "Ничего не подходит под выбранные фильтры" : "Пока нет данных о прокате — загляни попозже",
        filtered ? "🔍" : "🎬"
      );
      fadeIn(container);
      return;
    }

    const existing = singleColumnGuess ? findTheatersColumns(container) : null;
    const cols = existing || createTheatersColumns(container);

    for (const [i, column] of THEATERS_COLUMNS.entries()) {
      if (existing && trigger !== column.key) continue;
      if (existing) await fadeOut(cols[i]);
      if (isStale()) return;
      renderTheatersColumn(cols[i], column, data);
      if (existing) fadeIn(cols[i]);
    }
    if (!existing) fadeIn(container);
  } catch (e) {
    if (isStale()) return;
    theatersFullLoadPending = false;
    showLoadError(container, e);
  }
}

const seriesReleasesVisit = createRevisitTracker();
const seriesReleasesLoads = createLoadGuard();
let seriesReleasesPage = 1;
const seriesReleasesFilters = createFilterStore("filmroulette_series_releases_filters", {
  added: "all",
  status: "all",
  group: "none",
}, {
  allowed: {
    added: ["all", "hide", "only"],
    status: ["all", "new_series", "new_season", "airing"],
    group: ["none", "day"],
  },
});

function renderSeriesReleasesFilters() {
  const panel = ensureFilterPanel("series-releases-filters", "series-releases-section", "series-releases-container",
    { collapseOnDesktop: true });
  renderCatalogFilters(panel, {
    prefix: "series",
    store: seriesReleasesFilters,
    segments: [["added", "Показывать", ADDED_OPTIONS], ["status", "Что именно", SERIES_STATUS_OPTIONS]],
    onChange: () => {
      seriesReleasesPage = 1;
      renderSeriesReleasesFilters();
      loadSeriesReleases();
    },
  });
}

function seriesReleasesQuery() {
  return [
    `page=${seriesReleasesPage}`,
    `added=${seriesReleasesFilters.get("added")}`,
    `status=${seriesReleasesFilters.get("status")}`,
    `order=${isGroupedByDay(seriesReleasesFilters) ? "date" : "default"}`,
  ].join("&");
}

export async function loadSeriesReleases(fromNav) {
  const container = document.getElementById("series-releases-container");
  if (fromNav && seriesReleasesVisit.isRecent()) return;
  const isStale = seriesReleasesLoads.begin();
  renderSeriesReleasesFilters();

  const isFreshView = fromNav || !seriesReleasesVisit.hasLoaded();
  const fadeOutPromise = beginLoad(container, {fresh: isFreshView, skeleton: skeletonShowcaseHtml()});
  const panel = document.getElementById("series-releases-filters");
  setDrawerResultCount(panel, null);
  const dataPromise = api(`/api/series-releases?${seriesReleasesQuery()}`);

  try {
    const [data] = await Promise.all([dataPromise, fadeOutPromise]);
    if (isStale()) return;
    seriesReleasesVisit.markLoaded();
    setDrawerResultCount(panel, data.total);
    container.innerHTML = "";
    const releases = data.releases || [];

    if (!releases.length && data.total_pages <= 1) {
      const filtered = seriesReleasesFilters.activeCount() > 0;
      container.innerHTML = placeholderHtml(
        filtered
          ? "Ничего не подходит под выбранные фильтры"
          : "Пока нет анонсированных премьер с рейтингом 7+ — загляни попозже",
        filtered ? "🔍" : "📺"
      );
      fadeIn(container);
      return;
    }

    const seriesTitle = "📺 Премьеры и новые сезоны";
    container.appendChild(isGroupedByDay(seriesReleasesFilters)
      ? showcaseDayGroup(seriesTitle, groupByDay(releases), "series", false, null,
        "series_releases", loadSeriesReleases)
      : showcaseGroup(seriesTitle, releases, "series", false, null,
        "series_releases", loadSeriesReleases));

    if (data.total_pages > 1) {
      container.appendChild(paginationRow(data.page, data.total_pages, (p) => {
        seriesReleasesPage = p;
        loadSeriesReleases();
      }));
    }
    fadeIn(container);
  } catch (e) {
    if (isStale()) return;
    showLoadError(container, e);
  }
}
