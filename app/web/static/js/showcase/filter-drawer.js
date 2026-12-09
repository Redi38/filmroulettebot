// On phones the filter panels of the studio showcase, "Афиша" and "Премьеры
// сериалов" open as a bottom sheet instead of unfolding inside the page, so the
// list underneath keeps its place. The sheet is the panel's own body (the
// filter groups are the same elements, just in a fixed container); this module
// adds what a sheet needs on top: header, reset / done buttons, a backdrop,
// focus handling and swipe-down. Wider screens never use any of it.

export const NARROW_MQ = "(max-width: 899px)";
export const DRAWER_CLASS = "filter-panel-drawer";

const SWIPE_CLOSE_PX = 90;
const SWIPE_CLOSE_VELOCITY = 0.6; // px per ms

/** @type {{panel: HTMLElement, head: HTMLElement} | null} */
let active = null;
let backdrop = null;

function narrow() {
  return typeof window.matchMedia === "function" && window.matchMedia(NARROW_MQ).matches;
}

export function isDrawerLayout(panel) {
  return panel.classList.contains(DRAWER_CLASS) && narrow();
}

const bodyOf = (panel) => panel.querySelector(":scope > .filter-panel-body");

const CLOSE_ICON = `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor"
  stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
  <line x1="6" y1="6" x2="18" y2="18"></line><line x1="18" y1="6" x2="6" y2="18"></line></svg>`;

/**
 * The sheet's header and footer, to go around the panel's filter groups. They
 * sit in the DOM at every width and are only shown in the drawer layout (see
 * .filter-drawer-bar / .filter-drawer-footer in showcase.css).
 */
export function createDrawerChrome(panel, head) {
  const bar = document.createElement("div");
  bar.className = "filter-drawer-bar";
  bar.innerHTML = `
    <span class="filter-drawer-grab" aria-hidden="true"></span>
    <span class="filter-drawer-title">Фильтры</span>
    <button type="button" class="filter-drawer-close" aria-label="Закрыть">${CLOSE_ICON}</button>`;
  bar.querySelector(".filter-drawer-close").onclick = () => setDrawerOpen(panel, head, false);
  enableSwipeToClose(panel, head, bar);

  const footer = document.createElement("div");
  footer.className = "filter-drawer-footer";
  footer.innerHTML = `
    <button type="button" class="btn btn-ghost filter-drawer-reset">Сбросить</button>
    <button type="button" class="btn btn-primary filter-drawer-done">Показать</button>`;
  footer.querySelector(".filter-drawer-reset").onclick = () => { if (panel._resetFilters) panel._resetFilters(); };
  footer.querySelector(".filter-drawer-done").onclick = () => setDrawerOpen(panel, head, false);
  return {bar, footer};
}

/** "Показать 14"; plain "Показать" while the total isn't known (null). */
export function setDrawerResultCount(panel, count) {
  const btn = panel && panel.querySelector(".filter-drawer-done");
  if (btn) btn.textContent = count == null ? "Показать" : `Показать ${count}`;
}

/** "Сбросить" is only useful while something is filtered. */
export function setDrawerResetEnabled(panel, enabled) {
  const btn = panel.querySelector(".filter-drawer-reset");
  if (btn) btn.disabled = !enabled;
}

export function setDrawerOpen(panel, head, open) {
  const body = bodyOf(panel);
  if (!body) return;
  clearTimeout(body._collapseTimer);
  body.style.height = "";
  body.style.transform = "";
  body.style.transition = "";
  panel.classList.toggle("open", open);
  head.setAttribute("aria-expanded", open ? "true" : "false");

  if (open) {
    if (active && active.panel !== panel) setDrawerOpen(active.panel, active.head, false);
    active = {panel, head};
    body.setAttribute("role", "dialog");
    body.setAttribute("aria-modal", "true");
    body.setAttribute("aria-label", "Фильтры");
    showBackdrop(true);
    document.addEventListener("keydown", onKeydown);
    // Wait a frame: the sheet is still visibility:hidden until the class lands.
    requestAnimationFrame(() => {
      const first = body.querySelector(".filter-drawer-close");
      if (active && active.panel === panel && first) first.focus({preventScroll: true});
    });
    return;
  }

  if (!active || active.panel !== panel) return;
  active = null;
  body.removeAttribute("role");
  body.removeAttribute("aria-modal");
  body.removeAttribute("aria-label");
  showBackdrop(false);
  document.removeEventListener("keydown", onKeydown);
  // Hand focus back to the button that opened the sheet, unless the person has
  // already moved on (navigated elsewhere) and focus is no longer in the sheet.
  if (body.contains(document.activeElement) || document.activeElement === document.body) {
    head.focus({preventScroll: true});
  }
}

/** Closes whichever sheet is open — on navigation, or when the screen gets wide. */
export function closeFilterDrawers() {
  if (active) setDrawerOpen(active.panel, active.head, false);
}

function showBackdrop(on) {
  if (!backdrop) {
    backdrop = document.createElement("div");
    backdrop.className = "filter-drawer-backdrop";
    backdrop.onclick = closeFilterDrawers;
    document.body.appendChild(backdrop);
  }
  document.body.classList.toggle("filter-drawer-open", on);
  // Forces the closed state to be laid out first so the fade can run.
  void backdrop.offsetWidth;
  backdrop.classList.toggle("visible", on);
}

function onKeydown(e) {
  if (!active) return;
  if (e.key === "Escape") {
    e.preventDefault();
    closeFilterDrawers();
    return;
  }
  if (e.key !== "Tab") return;
  // Keep Tab inside the sheet while it is open.
  const body = bodyOf(active.panel);
  const focusable = [...body.querySelectorAll("button, [href], input, select, [tabindex]:not([tabindex='-1'])")]
    .filter((el) => !el.disabled && el.offsetParent !== null);
  if (!focusable.length) return;
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (!body.contains(document.activeElement)) {
    e.preventDefault();
    first.focus();
  } else if (e.shiftKey && document.activeElement === first) {
    e.preventDefault();
    last.focus();
  } else if (!e.shiftKey && document.activeElement === last) {
    e.preventDefault();
    first.focus();
  }
}

// Drag the header down to dismiss: the sheet follows the finger, then either
// slides away (far or fast enough) or springs back.
function enableSwipeToClose(panel, head, bar) {
  let startY = 0;
  let startT = 0;
  let dragging = false;
  const body = () => bodyOf(panel);

  bar.addEventListener("pointerdown", (e) => {
    if (e.target.closest(".filter-drawer-close")) return;
    dragging = true;
    startY = e.clientY;
    startT = e.timeStamp;
    bar.setPointerCapture(e.pointerId);
    body().style.transition = "none";
  });
  bar.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    body().style.transform = `translateY(${Math.max(0, e.clientY - startY)}px)`;
  });
  const end = (e) => {
    if (!dragging) return;
    dragging = false;
    const dy = e.clientY - startY;
    const velocity = dy / Math.max(1, e.timeStamp - startT);
    const b = body();
    b.style.transition = "";
    if (dy > SWIPE_CLOSE_PX || velocity > SWIPE_CLOSE_VELOCITY) {
      setDrawerOpen(panel, head, false);
    } else {
      b.style.transform = "";
    }
  };
  bar.addEventListener("pointerup", end);
  bar.addEventListener("pointercancel", end);
}

// Leaving the phone layout (rotating, resizing a window) while a sheet is open
// would leave the backdrop and the scroll lock behind.
if (typeof window.matchMedia === "function") {
  const mq = window.matchMedia(NARROW_MQ);
  const onChange = (e) => { if (!e.matches) closeFilterDrawers(); };
  if (mq.addEventListener) mq.addEventListener("change", onChange);
  else if (mq.addListener) mq.addListener(onChange);
}
window.addEventListener("popstate", closeFilterDrawers);

