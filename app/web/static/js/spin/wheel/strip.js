import { isWheelPostersEnabled } from "../settings/poster-toggle.js";
import { getDockFor, pluralizeTitles } from "./wheel-build.js";
import { WHEEL_WRAP_IDS, getWheelColors, getWheelStyle, wheelSpinState } from "./wheel-constants.js";
import { playWheelStop, playWheelTick } from "./wheel-audio.js";

// Horizontal roulette ("Лента"): a row of cards slides left to right under a
// fixed marker in the middle and slows down until the winner sits under it.
//
// The track is a flex row of absolutely-known cards, so its position is pure
// arithmetic: card i is centred at (i + 0.5) * STEP, and the track's
// translateX is chosen so that the wanted card lands on the viewport centre.
// Moving right means smaller indices come under the marker, so a spin
// prepends a run of filler cards plus the winner to the idle track and slides
// back towards them — the cards already on screen never get rebuilt.

const STRIP_MAX_WIDTH = 2200;
const STRIP_MIN_CARD = 88;
// Long and shallow: many small cards across, not a few tall ones.
const STRIP_MAX_CARD = 170;
const STRIP_CARDS_ACROSS = 7;
// The title label (+ its margin) sits above the strip; the wrap reserves the
// same amount below so the strip itself, not the pair, is what gets centred.
const STRIP_TITLE_RESERVE = 56;
// Room the title label above the strip and the page's bottom gap take.
const STRIP_VERTICAL_RESERVE = 90;
// Keep the strip this far from the fixed dock when it fits beside it, and give
// up on sitting beside it (drop below the dock instead) under this width.
const STRIP_DOCK_GAP = 28;
const STRIP_MIN_BESIDE_DOCK = 340;
const STRIP_GAP = 10;
const STRIP_PAD_Y = 18;
const STRIP_REDUCED_MS = 500;
const STRIP_WINNER_HOLD_MS = 700;

function prefersReducedMotion() {
  return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
}

// rAF is paused in background tabs; a spin that ends there must still end.
function scheduleFrame(cb) {
  return document.hidden
    ? { timeoutId: setTimeout(() => cb(performance.now()), 16) }
    : { rafId: requestAnimationFrame(cb) };
}
function cancelFrame(h) {
  if (!h) return;
  if (h.rafId != null) cancelAnimationFrame(h.rafId);
  if (h.timeoutId != null) clearTimeout(h.timeoutId);
}

function stripEase(t) { return 1 - Math.pow(1 - t, 4); }

// ---- layout ---------------------------------------------------------------

// Pure measurement (nothing here depends on the wrap's own padding), so it can
// be called on every resize to decide whether a rebuild is needed.
//
// The strip is as long as the page allows and centred on the page both ways.
// The fixed dock only matters if it would actually collide with the strip's
// resting position: when the dock is collapsed (or the window is tall) the
// strip simply runs under it at full length; otherwise it either narrows to
// stay beside the dock or, if that leaves it too short, drops below the dock.
function measureStrip(wrap) {
  const wrapRect = wrap.getBoundingClientRect();
  const fullW = Math.max(240, Math.min(STRIP_MAX_WIDTH, wrap.clientWidth - 8));
  const vh = document.documentElement.clientHeight || window.innerHeight;
  // The wrap ends where the page's own bottom padding begins; filling the
  // window past that made the document taller than the window, so a page
  // scrollbar showed up even though everything fitted.
  const main = wrap.closest("main");
  const bottomPad = main ? parseFloat(getComputedStyle(main).paddingBottom) || 0 : 0;
  const room = Math.max(0, vh - wrapRect.top - bottomPad - 2);

  const sizeFor = (viewW, clearance) => {
    const availH = room - clearance - STRIP_VERTICAL_RESERVE;
    const byWidth = viewW / STRIP_CARDS_ACROSS;
    const byHeight = (availH - STRIP_PAD_Y * 2) / 1.5;
    const cardW = Math.round(Math.max(STRIP_MIN_CARD, Math.min(STRIP_MAX_CARD, byWidth, byHeight)));
    const cardH = Math.round(cardW * 1.5);
    return { viewW, cardW, cardH, step: cardW + STRIP_GAP, viewH: cardH + STRIP_PAD_Y * 2, clearance };
  };

  let viewW = fullW;
  let clearance = 0;
  const dock = getDockFor(wrap);
  const pos = dock ? getComputedStyle(dock).position : "";
  if (dock && (pos === "fixed" || pos === "absolute")) {
    const d = dock.getBoundingClientRect();
    const centerX = wrapRect.left + wrapRect.width / 2;
    const restingTop = wrapRect.top + room / 2 - sizeFor(fullW, 0).viewH / 2;
    const collidesAcross = centerX + fullW / 2 > d.left;
    const collidesDown = d.bottom + 14 > restingTop;
    if (collidesAcross && collidesDown) {
      const safe = Math.floor((d.left - centerX - STRIP_DOCK_GAP) * 2);
      if (safe >= STRIP_MIN_BESIDE_DOCK) viewW = Math.min(fullW, safe);
      else clearance = Math.max(0, Math.ceil(d.bottom - wrapRect.top) + 14);
    }
  }
  return { ...sizeFor(viewW, clearance), room };
}

// On a tall window the free area under the dock is big, and centring the strip
// in it leaves the strip well below the middle of the screen. Pull it up to the
// window's centre, but never so far that its title would touch the dock. Works
// by growing the wrap's bottom padding (the flex column centres in what is
// left); returns the extra padding in px. Desktop layout only.
function stripLift(wrap, m) {
  if (!window.matchMedia || !window.matchMedia("(min-width: 900px)").matches) return 0;
  const vh = document.documentElement.clientHeight || window.innerHeight;
  const top = wrap.getBoundingClientRect().top;
  const center = top + (m.room + m.clearance) / 2;
  const lowestAllowed = top + m.clearance + STRIP_TITLE_RESERVE + 8 + m.viewH / 2;
  const target = Math.max(vh / 2, lowestAllowed);
  return target < center ? Math.round(2 * (center - target)) : 0;
}

// Called for the skeleton too, so the placeholder gets the strip's box.
export function applyStripWrapMetrics(wrap) {
  const m = measureStrip(wrap);
  // Fill the rest of the viewport so the flex column centres the strip on the
  // page; the bottom reserve cancels the title above it (see the constant).
  wrap.style.minHeight = m.room + "px";
  wrap.style.paddingTop = m.clearance + "px";
  const padBottom = STRIP_TITLE_RESERVE + stripLift(wrap, m);
  wrap.style.paddingBottom = padBottom + "px";
  wrap.style.setProperty("--strip-w", m.viewW + "px");
  wrap.style.setProperty("--strip-h", m.viewH + "px");
  wrap._stripClearance = m.clearance;
  wrap._stripPadBottom = padBottom;
  return m;
}

// The loading placeholder is an absolutely positioned overlay, so it does not
// see the wrap's padding. Give it the wrap's content box (inset by the same
// top clearance and bottom reserve) so its title + strip block is centred
// exactly where the real title + strip column ends up.
export function syncStripSkeleton(wrap, skelEl) {
  const skel = skelEl || wrap.querySelector(".wheel-settle-skeleton");
  if (!skel) return;
  const top = wrap._stripClearance || 0;
  const bottom = wrap._stripPadBottom || 0;
  skel.style.top = top + "px";
  skel.style.bottom = bottom + "px";
  // On a very short window the real column (title + strip) is taller than the
  // room measured for it and simply makes the wrap grow. The overlay can't
  // push the wrap open by itself, so give it the same minimum height.
  const col = skel.firstElementChild;
  const need = col ? Math.ceil(col.offsetHeight) + top + bottom : 0;
  if (need > (parseFloat(wrap.style.minHeight) || 0)) wrap.style.minHeight = need + "px";
}

// ---- weighted tape ----------------------------------------------------------
// In "По весу" mode the tape is laid out like the wheel's segments: every title
// owns a run of identical cards, and the run is longer the higher the title
// sits in the list, so the odds can be read straight off the tape. The server
// still picks the winner by the real weights; this only shapes what the viewer
// sees. The tape is one cyclic sequence (`seq`, heaviest titles first) of pool
// indices; every card remembers its position in it, so the idle drift and the
// spin simply walk along the sequence. With equal odds `seq` is just 0..n-1.
const STRIP_BLOCK_MAX = 6; // cards in the run of the heaviest title

function buildTape(n, weights) {
  const identity = { seq: Array.from({ length: n }, (_, i) => i), start: null, count: null };
  if (!Array.isArray(weights) || weights.length !== n) return identity;
  const w = weights.map((x) => Math.max(0, Number(x) || 0));
  const max = Math.max(...w);
  if (!(max > 0) || w.every((x) => x === w[0])) return identity; // equal odds: no bias
  const order = w.map((_, i) => i).sort((a, b) => w[b] - w[a] || a - b);
  const seq = [];
  const start = new Array(n);
  const count = new Array(n);
  for (const i of order) {
    const c = Math.max(1, Math.min(STRIP_BLOCK_MAX, Math.round((w[i] / max) * STRIP_BLOCK_MAX)));
    start[i] = seq.length;
    count[i] = c;
    for (let k = 0; k < c; k++) seq.push(i);
  }
  return { seq, start, count };
}

const wrapPos = (p, len) => ((p % len) + len) % len;

// ---- cards ----------------------------------------------------------------

function cssUrl(url) {
  return `url("${String(url).replace(/["\\\n]/g, (c) => encodeURIComponent(c))}")`;
}

function makeCard(strip, poolIdx) {
  const card = document.createElement("div");
  card.className = "strip-card";
  card.setAttribute("aria-hidden", "true");
  card.style.width = strip.cardW + "px";
  card.style.height = strip.cardH + "px";
  const poster = strip.posters && strip.postersOn ? strip.posters[poolIdx] : null;
  if (poster) {
    card.classList.add("strip-card--poster");
    card.style.backgroundImage = cssUrl(poster);
  } else {
    card.style.setProperty("--strip-card-c", strip.colors[poolIdx % strip.colors.length]);
    const label = document.createElement("span");
    label.className = "strip-card-title";
    label.style.fontSize = Math.max(12.8, strip.cardW * 0.095) + "px";
    label.textContent = strip.pool[poolIdx];
    card.appendChild(label);
  }
  return card;
}

// x such that card `index` is centred under the marker.
function trackXFor(strip, index) {
  return strip.viewW / 2 - (index + 0.5) * strip.step;
}

function setTrackX(strip, x) {
  strip.x = x;
  strip.track.style.transform = `translate3d(${x}px, 0, 0)`;
}

function cardIndexAt(strip, x) {
  const i = Math.floor((strip.viewW / 2 - x) / strip.step);
  return Math.max(0, Math.min(strip.nodes.length - 1, i));
}

function setCurrent(strip, index) {
  if (strip.currentIdx === index) return false;
  const prev = strip.nodes[strip.currentIdx];
  if (prev) prev.classList.remove("is-current");
  strip.currentIdx = index;
  const node = strip.nodes[index];
  if (node) node.classList.add("is-current");
  const label = strip.pool[strip.ids[index]] || "";
  if (strip.titleEl.textContent !== label) strip.titleEl.textContent = label;
  return true;
}

// The arrow behaves like the wheel's pointer: each card edge pushes it
// forward as the edge reaches the marker, and it springs back once the edge
// has passed. The push is computed from the track position itself (not from
// a timed animation that restarts on every card), so it is continuous at any
// speed. When cards fly by faster than the arrow could follow, the deflection
// shrinks to a light buzz instead of a violent shake.
const STRIP_ARROW_MAX_DEG = 16;
const STRIP_ARROW_RAMP = 0.32; // fraction of a card over which it is pushed

function updateArrow(strip, speedCardsPerSec) {
  if (!strip.arrow) return;
  // Position of the marker within the current card, 0 at its left edge.
  const raw = (strip.viewW / 2 - strip.x) / strip.step;
  const frac = raw - Math.floor(raw);
  const push = Math.max(0, 1 - frac / STRIP_ARROW_RAMP);
  const damp = Math.max(0.22, 1 - speedCardsPerSec / 30);
  strip.arrow.style.setProperty("--tilt", (push * push * STRIP_ARROW_MAX_DEG * damp).toFixed(2) + "deg");
}

function resetArrow(strip) {
  if (strip.arrow) strip.arrow.style.setProperty("--tilt", "0deg");
}

// ---- idle drift -----------------------------------------------------------
// Like the wheel's slow idle turn: the row keeps creeping to the right (the
// same direction a spin travels) until a spin takes over. Cards are recycled
// instead of the row growing — when the centre moves one card left of where
// it started, the last card goes to the front and the track is shifted back
// by exactly one step, so the picture does not change.
const STRIP_IDLE_CARDS_PER_SEC = 0.3;

function recycleOne(strip) {
  const lastNode = strip.nodes.pop();
  strip.ids.pop();
  strip.pos.pop();
  if (lastNode) lastNode.remove();
  const p = wrapPos(strip.pos[0] - 1, strip.seq.length);
  const poolIdx = strip.seq[p];
  const node = makeCard(strip, poolIdx);
  strip.ids.unshift(poolIdx);
  strip.pos.unshift(p);
  strip.nodes.unshift(node);
  strip.track.prepend(node);
  if (strip.currentIdx >= 0) strip.currentIdx += 1;
  setTrackX(strip, strip.x - strip.step);
}

export function stopStripIdle(strip) {
  if (!strip) return;
  strip.idleStopped = true;
  if (strip.idleRaf != null) cancelAnimationFrame(strip.idleRaf);
  strip.idleRaf = null;
}

function startStripIdle(strip) {
  stopStripIdle(strip);
  if (strip.spun || prefersReducedMotion()) return;
  strip.idleStopped = false;
  let last = performance.now();
  const frame = (now) => {
    if (strip.idleStopped || !strip.track.isConnected) { strip.idleRaf = null; return; }
    const dt = Math.min(64, now - last) / 1000;
    last = now;
    const wrap = strip.wrap;
    const paused = wheelSpinState.active
      || wrap.style.display === "none"
      || wrap.classList.contains("wheel-wrap--settling")
      || wrap.classList.contains("wheel-done");
    if (!paused) {
      setTrackX(strip, strip.x + strip.step * STRIP_IDLE_CARDS_PER_SEC * dt);
      while (cardIndexAt(strip, strip.x) < strip.half) recycleOne(strip);
      setCurrent(strip, cardIndexAt(strip, strip.x));
    }
    strip.idleRaf = requestAnimationFrame(frame);
  };
  strip.idleRaf = requestAnimationFrame(frame);
}

// ---- build ----------------------------------------------------------------

function sameList(a, b) {
  if (!a && !b) return true;
  return Array.isArray(a) && Array.isArray(b) && a.length === b.length && a.every((v, i) => v === b[i]);
}

// The previous tape's sequence positions around the card under the marker,
// 2 * half + 1 of them; whatever the old tape did not reach simply continues
// along the sequence.
function keptSequence(prev, strip, half) {
  const len = strip.seq.length;
  const out = new Array(2 * half + 1).fill(null);
  for (let i = -half; i <= half; i++) {
    const j = prev.currentIdx + i;
    if (j >= 0 && j < prev.pos.length) out[i + half] = prev.pos[j];
  }
  const first = out.findIndex((v) => v != null);
  if (first < 0) return null;
  for (let k = first - 1; k >= 0; k--) out[k] = wrapPos(out[k + 1] - 1, len);
  for (let k = first + 1; k < out.length; k++) {
    if (out[k] == null) out[k] = wrapPos(out[k - 1] + 1, len);
  }
  return out;
}

export function buildStrip(wrapId, pool, posters, opts) {
  const wrap = document.getElementById(wrapId);
  if (!wrap) return null;
  const skipEnter = !!(opts && opts.skipEnter);
  if (posters === undefined) posters = wrap._stripPosters;
  const weights = opts && opts.weights !== undefined ? opts.weights : wrap._stripWeights;

  const metrics = applyStripWrapMetrics(wrap);
  const prev = wrap._strip;
  const keepSequence = !!(opts && opts.keepSequence);
  // Same pool, same size, strip still mounted: nothing to rebuild.
  if (prev && prev.track.isConnected && sameList(prev.pool, pool)
      && sameList(prev.weights, weights)
      && prev.viewW === metrics.viewW && prev.cardW === metrics.cardW && prev.postersOn === isWheelPostersEnabled()) {
    prev.posters = posters;
    wrap._stripPosters = posters;
    if (prev.idleRaf == null) startStripIdle(prev);
    return prev;
  }

  stopStripIdle(prev);
  wrap.innerHTML = "";
  wrap.classList.remove("wheel-done");
  wrap.style.display = "flex";
  wrap._stripPool = pool;
  wrap._stripPosters = posters;
  wrap._stripWeights = weights;
  wrap._stripBuilt = { viewW: metrics.viewW, cardW: metrics.cardW, clearance: metrics.clearance };

  const titleEl = document.createElement("div");
  titleEl.className = "wheel-current-title";
  titleEl.setAttribute("aria-hidden", "true");
  wrap.appendChild(titleEl);

  const holder = document.createElement("div");
  holder.className = "strip-holder" + (getWheelStyle() === "neon" ? " strip-holder--neon" : "") + (skipEnter ? "" : " strip-holder--enter");
  holder.style.width = metrics.viewW + "px";
  holder.style.height = metrics.viewH + "px";
  holder.setAttribute("role", "img");
  holder.setAttribute("aria-label", `Лента рулетки, вариантов: ${pool.length}. Нажми «Крутить», чтобы выбрать случайный.`);

  const viewport = document.createElement("div");
  viewport.className = "strip-viewport";
  const track = document.createElement("div");
  track.className = "strip-track";
  track.style.gap = STRIP_GAP + "px";
  track.style.padding = STRIP_PAD_Y + "px 0";
  viewport.appendChild(track);
  holder.appendChild(viewport);

  const marker = document.createElement("div");
  marker.className = "strip-marker";
  const arrow = document.createElement("div");
  arrow.className = "strip-marker-arrow";
  marker.appendChild(arrow);
  holder.appendChild(marker);
  wrap.appendChild(holder);

  const countEl = document.createElement("div");
  countEl.className = "wheel-count-label";
  countEl.textContent = pluralizeTitles(pool.length);
  wrap.appendChild(countEl);

  const strip = {
    wrap, holder, track, marker, arrow, titleEl, pool, posters, weights,
    ...(() => { const t = buildTape(pool.length, weights); return { seq: t.seq, blockStart: t.start, blockCount: t.count }; })(),
    postersOn: isWheelPostersEnabled(),
    colors: getWheelColors(),
    ...metrics,
    ids: [], pos: [], nodes: [], x: 0, currentIdx: -1,
  };

  // Idle row: a walk along the tape from a random start (so the title in the
  // middle is drawn in proportion to its weight), with enough cards each side
  // to cover the viewport plus a spare.
  const half = Math.ceil(metrics.viewW / 2 / metrics.step) + 2;
  strip.half = half;
  const len = strip.seq.length;
  const startAt = Math.floor(Math.random() * len);
  // A rebuild caused only by a resize keeps the titles that were on the tape,
  // centred on the one under the marker, instead of drawing a new set.
  const kept = keepSequence && prev && prev.currentIdx >= 0 && sameList(prev.pool, pool)
    && sameList(prev.weights, weights) ? keptSequence(prev, strip, half) : null;
  const frag = document.createDocumentFragment();
  for (let i = -half; i <= half; i++) {
    const p = kept ? kept[i + half] : wrapPos(startAt + i, len);
    const poolIdx = strip.seq[p];
    strip.pos.push(p);
    strip.ids.push(poolIdx);
    const node = makeCard(strip, poolIdx);
    strip.nodes.push(node);
    frag.appendChild(node);
  }
  track.appendChild(frag);
  setTrackX(strip, trackXFor(strip, half));
  setCurrent(strip, half);

  wrap._strip = strip;
  startStripIdle(strip);
  if (!skipEnter && !wrap.classList.contains("wheel-wrap--settling")) {
    requestAnimationFrame(() => requestAnimationFrame(() => holder.classList.remove("strip-holder--enter")));
  }
  return strip;
}

// Resize: rebuild only when the strip's width actually changed.
export function rebuildVisibleStrips() {
  if (wheelSpinState.active) return;
  for (const id of WHEEL_WRAP_IDS) {
    const wrap = document.getElementById(id);
    if (!wrap || wrap.style.display === "none" || !wrap._strip || !wrap._stripPool) continue;
    if (wrap.classList.contains("wheel-wrap--settling")) continue;
    if (wrap.classList.contains("wheel-done")) continue;
    // Width, viewport height and the dock all feed the card size and the
    // clearance, so compare the whole measurement, not just the width.
    const m = measureStrip(wrap);
    const built = wrap._stripBuilt || {};
    if (Math.abs(m.viewW - (built.viewW || 0)) < 3 && m.cardW === built.cardW
        && m.clearance === built.clearance) {
      // Same cards, but the window's height may have changed: re-fit the wrap
      // (its height and where the strip sits in it) without touching the tape.
      applyStripWrapMetrics(wrap);
      continue;
    }
    buildStrip(id, wrap._stripPool, wrap._stripPosters, { skipEnter: true, keepSequence: true, weights: wrap._stripWeights });
  }
}

// ---- spin -----------------------------------------------------------------

function shuffledFiller(n, count, avoid) {
  const out = [];
  let last = avoid;
  while (out.length < count) {
    const order = Array.from({ length: n }, (_, i) => i);
    for (let i = n - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [order[i], order[j]] = [order[j], order[i]];
    }
    for (const idx of order) {
      if (n > 1 && idx === last) continue; // no identical neighbours
      out.push(idx);
      last = idx;
      if (out.length === count) break;
    }
  }
  return out;
}

export function spinStripTo(wrap, winnerIndex, durationMs) {
  const strip = wrap._strip;
  if (!strip) return Promise.resolve();
  wheelSpinState.active = true;
  stopStripIdle(strip);
  strip.spun = true;

  const reduced = prefersReducedMotion();
  const duration = reduced ? Math.min(durationMs, STRIP_REDUCED_MS) : durationMs;
  const n = strip.pool.length;
  const half = strip.half;

  // Cards to travel: enough that the fast part is a blur, few enough to keep
  // the DOM small. Always more than the on-screen window so the winner starts
  // off-screen.
  const travel = reduced ? half + 6 : Math.max(half + 14, Math.min(64, Math.round((duration / 1000) * 8)));
  const leftCount = half + 1;
  const fillerCount = travel - half - 1;

  const winnerNodeIdx = leftCount; // index in the new array
  let prepend;
  let prependPos;
  if (strip.blockStart) {
    // Walk the tape: the winner lands on a random card of its own run, with
    // the sequence continuing on both sides, so the run is what slows to a stop.
    const len = strip.seq.length;
    const pw = strip.blockStart[winnerIndex] + Math.floor(Math.random() * strip.blockCount[winnerIndex]);
    prependPos = Array.from({ length: leftCount + 1 + fillerCount }, (_, k) => wrapPos(pw - leftCount + k, len));
    prepend = prependPos.map((p) => strip.seq[p]);
  } else {
    const left = shuffledFiller(n, leftCount, winnerIndex);
    const filler = shuffledFiller(n, fillerCount, winnerIndex);
    prepend = [...left, winnerIndex, ...filler];
    prependPos = prepend; // identity sequence: position == pool index
  }

  const frag = document.createDocumentFragment();
  const newNodes = prepend.map((poolIdx) => {
    const node = makeCard(strip, poolIdx);
    frag.appendChild(node);
    return node;
  });
  strip.track.prepend(frag);
  strip.ids = [...prepend, ...strip.ids];
  strip.pos = [...prependPos, ...strip.pos];
  strip.nodes = [...newNodes, ...strip.nodes];
  strip.currentIdx += prepend.length; // indices shifted by the prepended run
  // Keep the picture still: shift by exactly the width that was added.
  setTrackX(strip, strip.x - prepend.length * strip.step);

  const startX = strip.x;
  const jitter = (Math.random() - 0.5) * strip.cardW * 0.6;
  const endX = trackXFor(strip, winnerNodeIdx) + jitter;
  strip.winnerNodeIdx = winnerNodeIdx;
  strip.titleEl.classList.remove("wheel-current-title--win");
  strip.holder.classList.remove("strip-holder--won");

  const totalDelta = endX - startX;

  return new Promise((resolve) => {
    const t0 = performance.now();
    let handle;
    let lastX = startX;
    let lastT = t0;
    const onFrame = (x, playTick) => {
      const now = performance.now();
      setTrackX(strip, x);
      const idx = cardIndexAt(strip, x);
      if (setCurrent(strip, idx) && playTick) playWheelTick();
      if (!reduced) {
        const dt = Math.max(1, now - lastT) / 1000;
        updateArrow(strip, Math.abs(x - lastX) / strip.step / dt);
      }
      lastX = x;
      lastT = now;
    };
    const tick = (now) => {
      const t = Math.min(1, (now - t0) / duration);
      onFrame(startX + totalDelta * stripEase(t), true);
      if (t < 1) { handle = scheduleFrame(tick); return; }
      cancelFrame(handle);
      playWheelStop();
      resetArrow(strip);
      wheelSpinState.active = false;
      resolve();
    };
    handle = scheduleFrame(tick);
  });
}

// Landing: dim the losers, glow the winner, let the title pop, hold a beat.
export function highlightStripWinner(wrap) {
  const strip = wrap._strip;
  if (!strip) return Promise.resolve();
  const winner = strip.nodes[strip.winnerNodeIdx];
  strip.holder.classList.add("strip-holder--won");
  if (winner) winner.classList.add("is-winner");
  setCurrent(strip, strip.winnerNodeIdx);
  strip.titleEl.classList.remove("wheel-current-title--win");
  void strip.titleEl.offsetWidth;
  strip.titleEl.classList.add("wheel-current-title--win");
  return new Promise((r) => setTimeout(r, prefersReducedMotion() ? 200 : STRIP_WINNER_HOLD_MS));
}

// Poster toggle: re-style the cards that are on screen in place.
export function restyleStripCards(wrap) {
  const strip = wrap && wrap._strip;
  if (!strip) return;
  strip.postersOn = isWheelPostersEnabled();
  strip.nodes.forEach((old, i) => {
    const fresh = makeCard(strip, strip.ids[i]);
    for (const flag of ["is-current", "is-winner"]) {
      if (old.classList.contains(flag)) fresh.classList.add(flag);
    }
    old.replaceWith(fresh);
    strip.nodes[i] = fresh;
  });
}
