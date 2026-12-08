import { debounce } from "../core/utils.js";
import { STATUS_ALL, STATUS_DONE, STATUS_OPEN } from "./filter.js";
import { animatePanelHeight } from "./height-anim.js";
import { renderHistoryList } from "./list.js";
import { HISTORY_PAGE_SIZE, historyState } from "./state.js";

// The history panel's search box and status filter. Built once by shell.js;
// they only change what renderHistoryList() shows (see filter.js for the rules).

const SEARCH_ICON = `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor"
  stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
  <circle cx="11" cy="11" r="7"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line></svg>`;
const STATUS_OPTIONS = [
  [STATUS_ALL, "Все"],
  [STATUS_OPEN, "Не подтверждены"],
  [STATUS_DONE, "Подтверждены"],
];

export function createHistoryToolbar() {
  const bar = document.createElement("div");
  bar.className = "hist-toolbar";
  bar.innerHTML = `
    <div class="hist-search">
      <span class="hist-search-icon">${SEARCH_ICON}</span>
      <input id="hist-search" type="search" placeholder="Поиск по истории" aria-label="Поиск по истории"
             autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="search">
      <button type="button" class="hist-search-clear" aria-label="Очистить поиск" hidden>✕</button>
    </div>
    <div class="hist-status" role="group" aria-label="Фильтр по статусу"></div>
    <div class="hist-tools">
      <span id="hist-summary" class="hist-summary" role="status" aria-live="polite">Всего: 0</span>
    </div>`;

  const input = bar.querySelector("#hist-search");
  const clearBtn = bar.querySelector(".hist-search-clear");
  const statusRow = bar.querySelector(".hist-status");

  for (const [value, label] of STATUS_OPTIONS) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "hist-status-btn";
    btn.dataset.status = value;
    btn.textContent = label;
    btn.onclick = () => setFilters({status: value});
    statusRow.appendChild(btn);
  }

  const applyQuery = debounce(() => setFilters({query: input.value}, {animate: false}), 120);
  input.addEventListener("input", () => {
    clearBtn.hidden = !input.value;
    applyQuery();
  });
  input.addEventListener("keydown", (ev) => {
    // Esc first empties the box; only on an empty one does it reach the panel
    // and close it.
    if (ev.key === "Escape" && input.value) {
      ev.stopPropagation();
      clearSearch();
    }
  });
  clearBtn.onclick = () => { clearSearch(); input.focus(); };
  function clearSearch() {
    input.value = "";
    clearBtn.hidden = true;
    setFilters({query: ""}, {animate: false});
  }

  syncToolbar(bar);
  return bar;
}

// Everything the toolbar does funnels through here: update the state, show the
// first page of the new result, and glide the panel to its height.
function setFilters(patch, {animate = true} = {}) {
  Object.assign(historyState, patch, {shown: HISTORY_PAGE_SIZE});
  syncToolbar();
  animatePanelHeight(() => renderHistoryList({animate}));
}

/** Puts the toolbar's controls in line with historyState (after a reset or a tab change). */
export function syncToolbar(root = document.getElementById("history-container")) {
  if (!root) return;
  const input = root.querySelector("#hist-search");
  if (input && input.value !== historyState.query) input.value = historyState.query;
  const clearBtn = root.querySelector(".hist-search-clear");
  if (clearBtn) clearBtn.hidden = !historyState.query;
  for (const btn of root.querySelectorAll(".hist-status-btn")) {
    const on = btn.dataset.status === historyState.status;
    btn.classList.toggle("active", on);
    btn.setAttribute("aria-pressed", String(on));
  }
}

/** "Сбросить поиск и фильтры" on the empty result. */
export function resetHistoryFilters() {
  setFilters({query: "", status: STATUS_ALL}, {animate: false});
}

document.getElementById("history-panel").addEventListener("click", (ev) => {
  if (ev.target.closest("[data-hist-action='reset-filters']")) resetHistoryFilters();
});
