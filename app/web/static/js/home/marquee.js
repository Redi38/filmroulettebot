import { openPosterInfoModal } from "../core/modal.js";
import { debounce, imgSrc } from "../core/utils.js";

// The home screen's running poster rows: building them, sizing them to the
// viewport, and the pause / resume bookkeeping that keeps them from jumping
// when the screen is left or the tab is backgrounded.

let marqueeShownAt = 0;

function marqueeAnimationOf(track) {
  if (typeof track.getAnimations !== "function") return null;
  const running = track.getAnimations();
  return running.length ? running[0] : null;
}

export function pauseHomeMarquee() {
  if (!marqueeShownAt) return;
  const elapsed = performance.now() - marqueeShownAt;
  marqueeShownAt = 0;
  for (const track of document.querySelectorAll(".marquee-track")) {
    const anim = marqueeAnimationOf(track);
    track._marqueeTime = anim && typeof anim.currentTime === "number"
      ? anim.currentTime
      : (track._marqueeTime || 0) + elapsed;
  }
  suspendMarqueeAnimation(true);
}

// Freeze the rows with a CSS class (css/home.css: .marquee-suspended) instead
// of only remembering where they were. A background tab's animation clock is
// not updated while hidden, so a still-running animation gets the whole hidden
// time added on the first frame after coming back — the poster row visibly
// snapped forward. Doing it in CSS (not Animation.pause()/play()) keeps it
// composable with the hover / keyboard-focus / stop-button pauses: whichever
// still applies keeps the row stopped, and nothing gets stuck.
function suspendMarqueeAnimation(on) {
  const block = document.getElementById("home-collection-block");
  if (!block) return;
  block.classList.toggle("marquee-suspended", on);
  if (on) {
    // Read the computed state so the pause is applied right now, before the
    // (possibly throttled) next frame, rather than sometime later.
    for (const track of document.querySelectorAll(".marquee-track")) void getComputedStyle(track).animationPlayState;
  }
}

function seekMarqueeTrack(track) {
  const saved = track._marqueeTime || 0;
  if (!saved) return true;
  const anim = marqueeAnimationOf(track);
  if (anim) {
    try {
      // Still held where suspendMarqueeAnimation() froze it (it can drift a
      // frame or two past the saved time before the pause lands): rewinding
      // it now would only make the row step backwards a few pixels. A real
      // drift or a fresh animation that restarted at 0 is far outside this.
      const held = anim.currentTime;
      if (typeof held === "number" && held >= saved && held - saved < 250) return true;
      anim.currentTime = saved;
      return true;
    } catch (e) {
      // fall through to the delay fallback
    }
  }
  const duration = parseFloat(getComputedStyle(track).animationDuration);
  if (!duration) return false;
  // Each row carries its own --marquee-duration, so the offset is taken
  // modulo that row's cycle rather than a shared one.
  track.style.animationDelay = `-${(saved / 1000) % duration}s`;
  return true;
}

export function resumeHomeMarquee() {
  if (marqueeShownAt) return;
  marqueeShownAt = performance.now();
  for (const track of document.querySelectorAll(".marquee-track")) {
    // The section may only have become visible this tick, in which case the
    // new animation does not exist yet — retry once on the next frame rather
    // than leaving the row stuck at the start.
    if (!seekMarqueeTrack(track)) requestAnimationFrame(() => seekMarqueeTrack(track));
  }
  // The time was restored above while the rows were still frozen; let them
  // run again from the next rendered frame, which has a fresh clock.
  requestAnimationFrame(() => { if (marqueeShownAt) suspendMarqueeAnimation(false); });
}

export function renderHomeMarquee(posters) {
  const block = document.getElementById("home-collection-block");
  const track1 = document.getElementById("home-marquee-track-1");
  const track2 = document.getElementById("home-marquee-track-2");
  const row2 = document.getElementById("home-marquee-2");

  if (!posters.length) {
    block.style.display = "none";
    return;
  }

  const half = Math.ceil(posters.length / 2);
  const rowA = posters.slice(0, half);
  const rowB = posters.slice(half);

  fillMarqueeTrack(track1, rowA.length ? rowA : posters);
  if (rowB.length) {
    row2.style.display = "";
    fillMarqueeTrack(track2, rowB);
  } else {
    row2.style.display = "none";
  }

  block.style.display = "";
  syncMarqueeSize();
}

export function syncMarqueeSize() {
  const block = document.getElementById("home-collection-block");
  const section = document.getElementById("home-section");
  if (!block || !section || !section.classList.contains("active") || block.style.display === "none") return;

  const heroWrap = section.querySelector(".home-content-wrap");
  const label = block.querySelector(".home-collection-label");
  const row2 = document.getElementById("home-marquee-2");
  if (!heroWrap || !label) return;

  document.documentElement.style.removeProperty("--marquee-poster-h");
  document.documentElement.style.removeProperty("--marquee-poster-w");

  const mainEl = section.closest("main");
  const mainBottomPadding = mainEl ? parseFloat(getComputedStyle(mainEl).paddingBottom) || 0 : 0;
  const blockStyles = getComputedStyle(block);
  const blockMarginBottom = parseFloat(blockStyles.marginBottom) || 0;
  const lastRow = row2 && row2.style.display !== "none" ? row2 : document.getElementById("home-marquee");
  const lastRowMarginBottom = lastRow ? parseFloat(getComputedStyle(lastRow).marginBottom) || 0 : 0;

  const heroRect = heroWrap.getBoundingClientRect();
  const labelRect = label.getBoundingClientRect();
  const rowCount = row2 && row2.style.display !== "none" ? 2 : 1;
  const rowGap = 10;
  const safetyMargin = 28;
  const trailingChrome = mainBottomPadding + blockMarginBottom + lastRowMarginBottom + safetyMargin;

  const availableForRows = window.innerHeight - heroRect.bottom - labelRect.height
    - (rowCount - 1) * rowGap - trailingChrome;
  let posterH = Math.floor(availableForRows / rowCount);
  posterH = Math.max(110, Math.min(360, posterH));
  const posterW = Math.round(posterH * (140 / 210));

  document.documentElement.style.setProperty("--marquee-poster-h", posterH + "px");
  document.documentElement.style.setProperty("--marquee-poster-w", posterW + "px");
}

const debouncedSyncMarqueeSize = debounce(syncMarqueeSize, 120);

let lastMarqueeViewportWidth = window.innerWidth;
function handleMarqueeViewportResize() {
  if (window.innerWidth === lastMarqueeViewportWidth) return;
  lastMarqueeViewportWidth = window.innerWidth;
  debouncedSyncMarqueeSize();
}
window.addEventListener("resize", handleMarqueeViewportResize);
window.addEventListener("orientationchange", () => {
  lastMarqueeViewportWidth = window.innerWidth;
  debouncedSyncMarqueeSize();
});

function fillMarqueeTrack(track, posters) {
  const frag = document.createDocumentFragment();
  // The track holds the list twice so the loop is seamless. Only the first
  // copy is exposed to assistive tech and the tab order; the second is
  // aria-hidden + tabindex="-1" (NOT inert: it must stay clickable, because
  // it is half of what a mouse or touch user actually sees scrolling by).
  [...posters, ...posters].forEach((item, i) => {
    const isCopy = i >= posters.length;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "marquee-poster-item";
    btn.onclick = () => openPosterInfoModal(item.category, item.original_title || item.title);
    if (isCopy) {
      btn.setAttribute("aria-hidden", "true");
      btn.tabIndex = -1;
    }

    const img = document.createElement("img");
    img.className = "marquee-poster";
    img.src = imgSrc(item.poster_url);
    // The image is the button's only content, so its alt IS the button's name.
    img.alt = item.title || "";
    img.draggable = false;
    btn.appendChild(img);

    frag.appendChild(btn);
  });
  track.innerHTML = "";
  track.appendChild(frag);

  const seconds = Math.max(18, posters.length * 4.5);
  track.style.setProperty("--marquee-duration", `${seconds}s`);
}

// Tabbing to a poster that is currently scrolled out of view makes the browser
// scroll the clipped .marquee sideways to reveal it (the row is paused while
// it has focus, see css/home.css). When focus leaves the row, snap that back
// so the looping animation resumes from its own origin instead of offset.
for (const marquee of document.querySelectorAll(".marquee")) {
  marquee.addEventListener("focusout", (ev) => {
    if (!marquee.contains(ev.relatedTarget)) marquee.scrollLeft = 0;
  });
}

// Visible stop/start control for the running posters (WCAG 2.2.2). Hover and
// keyboard focus already pause the rows, but touch users had no way to stop
// them. Purely a CSS class flip (.marquee-stopped), so it does not interfere
// with the currentTime bookkeeping used by pauseHomeMarquee/resumeHomeMarquee.
const MARQUEE_STOPPED_KEY = "filmroulette_marquee_stopped";
(function initMarqueeToggle() {
  const btn = document.getElementById("home-marquee-toggle");
  const block = document.getElementById("home-collection-block");
  if (!btn || !block) return;

  function apply(stopped) {
    block.classList.toggle("marquee-stopped", stopped);
    btn.setAttribute("aria-label", stopped ? "Запустить прокрутку афиши" : "Остановить прокрутку афиши");
  }
  let stopped = false;
  try { stopped = localStorage.getItem(MARQUEE_STOPPED_KEY) === "1"; } catch (e) { /* storage blocked */ }
  apply(stopped);

  btn.addEventListener("click", () => {
    stopped = !stopped;
    apply(stopped);
    try { localStorage.setItem(MARQUEE_STOPPED_KEY, stopped ? "1" : "0"); } catch (e) { /* ignore */ }
  });
})();
