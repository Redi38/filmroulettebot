import { ALL_CATS } from "../core/constants.js";
import { escapeHtml, imgSrc } from "../core/utils.js";
import { humanizeShowcaseDate } from "../showcase/date.js";
import { isAutoWatchEnabled } from "../spin/settings/auto-watch-toggle.js";
import { reducedMotion } from "../core/motion.js";

// Result card HTML rendering (poster, meta, actions).

const CARD_ICON = {
  tomato: `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="14" r="8"></circle><path d="M12 6V3"></path><path d="m8 5 4 3 4-3"></path></svg>`,
  star: `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"></polygon></svg>`,
  calendar: `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line></svg>`,
  clock: `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"></circle><polyline points="12 7 12 12 16 14"></polyline></svg>`,
  layers: `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"></polygon><polyline points="2 17 12 22 22 17"></polyline><polyline points="2 12 12 17 22 12"></polyline></svg>`,
  film: `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="18" rx="2"></rect><line x1="7" y1="3" x2="7" y2="21"></line><line x1="17" y1="3" x2="17" y2="21"></line><line x1="2" y1="9" x2="7" y2="9"></line><line x1="2" y1="15" x2="7" y2="15"></line><line x1="17" y1="9" x2="22" y2="9"></line><line x1="17" y1="15" x2="22" y2="15"></line></svg>`,
  tag: `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20.59 13.41 11 3.83A2 2 0 0 0 9.59 3H4a1 1 0 0 0-1 1v5.59a2 2 0 0 0 .59 1.41l9.58 9.59a2 2 0 0 0 2.83 0l4.59-4.59a2 2 0 0 0 0-2.83Z"></path><circle cx="7.5" cy="7.5" r="1.5"></circle></svg>`,
  users: `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><path d="M23 21v-2a4 4 0 0 0-3-3.87"></path><path d="M16 3.13a4 4 0 0 1 0 7.75"></path></svg>`,
  clapper: `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20.2 6 3 11l-.9-2.4c-.3-1 .2-2.1 1.3-2.4l13.9-4c1-.3 2.1.2 2.4 1.3Z"></path><path d="m6.2 5.3 3.1 4"></path><path d="m12.4 3.4 3.1 4"></path><path d="M3 11h18v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"></path></svg>`,
  camera: `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m22 8-6 4 6 4V8Z"></path><rect x="2" y="6" width="14" height="12" rx="2"></rect></svg>`,
  tv: `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="7" width="20" height="14" rx="2"></rect><polyline points="17 2 12 7 7 2"></polyline></svg>`,
  bolt: `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon></svg>`,
  moon: `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79Z"></path></svg>`,
};

const CATEGORY_ICON = {movies: "clapper", cartoons: "camera", series: "tv", marvel: "bolt", dc: "moon"};

export function metaLine(icon, text) {
  return `<div class="meta"><span class="meta-icon">${CARD_ICON[icon]}</span><span>${text}</span></div>`;
}

// Tomatometer line, colored by score: under 50 red, 50–74 yellow, 75+ green.
// `animate` opts into the same count-up as the main rating.
export function rtRatingLine(value, animate) {
  const score = parseInt(value, 10);
  if (isNaN(score)) return "";
  const tone = score >= 75 ? "rt-good" : score >= 50 ? "rt-mid" : "rt-bad";
  const number = animate
    ? `<span class="rating-value ${tone}" data-target="${score}">0</span>`
    : `<span class="rating-value-static ${tone}">${score}</span>`;
  return metaLine("tomato", `${number}%`);
}

export function renderCard(data, opts) {
  opts = opts || {};
  const showActions = opts.actions !== false;
  // `img-pending` keeps the shimmer running inside the poster's reserved box
  // (`aspect-ratio` in buttons-cards.css) until the bytes arrive, so the meta
  // lines below never shift down when the image finally paints.
  const poster = data.poster_url
    ? `<img class="poster fade-in img-pending" src="${escapeHtml(imgSrc(data.poster_url))}" alt="" decoding="async">`
    : "";
  const ratingNum = parseFloat(data.rating);
  const rating = (data.rating !== "—" && !isNaN(ratingNum))
    ? `<span class="rating-value" data-target="${ratingNum}">0</span>/10`
    : "—";
  let extra = "";
  if (data.runtime) extra += metaLine("clock", `${data.runtime} мин.`);
  if (data.seasons) extra += metaLine("layers", `Сезонов: ${data.seasons}`) + metaLine("film", `Эпизодов: ${data.episodes ?? "—"}`);
  const link = data.watch_link ? `<a class="watch-link" href="${escapeHtml(data.watch_link)}" target="_blank" rel="noopener">Смотреть онлайн</a>` : "";
  const autoWatchOn = typeof isAutoWatchEnabled !== "function" || isAutoWatchEnabled();
  const autoWatchHint = (showActions && data.watch_link && autoWatchOn) ? `
      <div class="auto-watch-hint"><span class="auto-watch-hint-text"></span></div>` : "";
  const catLabel = (ALL_CATS[data.category] || data.category).replace(/^\S+\s+/, "");
  const actionsHtml = showActions ? `
      <div class="card-actions">
        <button class="btn btn-success btn" data-card-action="confirm">Подтвердить</button>
        <button class="btn btn-reroll btn" data-card-action="reroll">Перекрутить</button>
      </div>
      <div class="sequel-prompt" id="sequel-prompt" style="display:none"></div>` : "";
  return `
    <div class="card card-stagger" data-category="${escapeHtml(data.category)}" data-title="${escapeHtml(data.title)}">
      ${poster}
      <div class="card-body">
        <div class="title copy-title" data-card-action="copy-title" title="Нажмите, чтобы скопировать">${escapeHtml(data.title)}</div>
        <span class="cat-badge">${CARD_ICON[CATEGORY_ICON[data.category] || "tag"]}${catLabel}</span>
        ${metaLine("star", rating)}
        ${rtRatingLine(data.rt_rating, true)}
        ${metaLine("calendar", escapeHtml(humanizeShowcaseDate(String(data.release_date), false)))}
        ${extra}
        ${metaLine("tag", escapeHtml(data.genres))}
        ${metaLine("users", escapeHtml(data.actors))}
        <div class="overview">${escapeHtml(data.overview)}</div>
        ${autoWatchHint}
        ${link}
        ${actionsHtml}
      </div>
    </div>`;
}

const RATING_ANIM_MS = 1100;

function easeOutCubic(t) { return 1 - Math.pow(1 - t, 3); }

function animateRatingValue(el) {
  if (!el || el.dataset.animated === "1") return;
  el.dataset.animated = "1";
  const target = parseFloat(el.dataset.target);
  if (isNaN(target)) return;
  const decimals = (el.dataset.target.split(".")[1] || "").length;
  if (reducedMotion()) {
    el.textContent = target.toFixed(decimals);
    return;
  }
  const start = performance.now();
  function tick(now) {
    const t = Math.min(1, (now - start) / RATING_ANIM_MS);
    const value = target * easeOutCubic(t);
    el.textContent = value.toFixed(decimals);
    if (t < 1) requestAnimationFrame(tick);
    else el.textContent = target.toFixed(decimals);
  }
  requestAnimationFrame(tick);
}

// Posters used to drop `img-pending` from an inline onload attribute; the
// same observer that animates the rating now wires that up, so the templates
// stay free of inline handlers (CSP-friendly).
function settlePendingImage(img) {
  const done = () => img.classList.remove("img-pending");
  if (img.complete) { done(); return; }
  img.addEventListener("load", done, {once: true});
  img.addEventListener("error", done, {once: true});
}

if (typeof MutationObserver !== "undefined" && typeof document !== "undefined") {
  const ratingObserver = new MutationObserver((mutations) => {
    for (const m of mutations) {
      for (const node of m.addedNodes) {
        if (node.nodeType !== 1) continue;
        if (node.matches && node.matches(".rating-value")) animateRatingValue(node);
        if (node.querySelectorAll) node.querySelectorAll(".rating-value").forEach(animateRatingValue);
        if (node.matches && node.matches("img.img-pending")) settlePendingImage(node);
        if (node.querySelectorAll) node.querySelectorAll("img.img-pending").forEach(settlePendingImage);
      }
    }
  });
  document.addEventListener("DOMContentLoaded", () => {
    ratingObserver.observe(document.body, {childList: true, subtree: true});
  });
}
