import { getDockFor } from "./wheel-constants.js";

// Roulette wheel: sizing constants, the layout math, and applying the result to
// the wrap (its padding and min-height).

export const WHEEL_MIN_SIZE = 260;
const WHEEL_MAX_SIZE = 1100;
export const WHEEL_VERTICAL_RESERVE = 70;

function fontsSettled() {
  const fontsReady = (document.fonts && document.fonts.ready)
    ? document.fonts.ready
    : Promise.resolve();
  return Promise.race([fontsReady, new Promise((resolve) => setTimeout(resolve, 800))]);
}

export function nextSettledFrame() {
  return fontsSettled().then(() => new Promise((resolve) => {
    requestAnimationFrame(() => requestAnimationFrame(resolve));
  }));
}

export function computeWheelSize(availableWidth, availableHeight) {
  return Math.min(
    Math.max(Math.min(availableWidth, availableHeight - WHEEL_VERTICAL_RESERVE) - 4, WHEEL_MIN_SIZE),
    WHEEL_MAX_SIZE
  );
}

// Cumulative segment boundaries in degrees (0..360, starting at the top),
// sized proportionally to `weights`. Falls back to equal segments when
// weights is missing or malformed, so a classic (non-weighted) wheel is
// unchanged from equal division.
export function computeWheelBoundaries(n, weights) {
  if (!weights || weights.length !== n || n === 0) {
    const seg = 360 / n;
    return Array.from({length: n}, (_, i) => ({start: i * seg, end: (i + 1) * seg}));
  }
  const total = weights.reduce((a, b) => a + b, 0) || n;
  let acc = 0;
  return weights.map((w) => {
    const start = acc;
    acc += (Math.max(w, 0) / total) * 360;
    return {start, end: acc};
  });
}

export function getWheelBottomGap(wrap) {
  const mainEl = wrap.closest("main");
  const paddingBottom = mainEl ? parseFloat(getComputedStyle(mainEl).paddingBottom) || 0 : 0;
  return Math.max(16, paddingBottom);
}

export function computeDockClearance(wrap, dock) {
  if (!dock) return 0;
  const dockPos = getComputedStyle(dock).position;
  if (dockPos !== "absolute" && dockPos !== "fixed") return 0;
  const dockRect = dock.getBoundingClientRect();
  const wrapRect = wrap.getBoundingClientRect();
  const wrapTop = wrapRect.top - (parseFloat(wrap.style.paddingTop) || 0);
  if (dockRect.bottom <= wrapTop) return 0;
  const availableWidth = wrap.clientWidth;
  const viewportHeight = document.documentElement.clientHeight || window.innerHeight;
  const provisionalHeight = viewportHeight - wrapTop - getWheelBottomGap(wrap);
  const provisionalSize = computeWheelSize(availableWidth, provisionalHeight);
  const contentCenterX = wrapRect.left + wrapRect.width / 2;
  const contentRight = contentCenterX + provisionalSize / 2;
  if (contentRight <= dockRect.left) return 0;
  return Math.max(0, Math.ceil(dockRect.bottom - wrapTop) + 14);
}

export function predictWheelSize(wrap) {
  const dock = getDockFor(wrap);
  const dockClearance = computeDockClearance(wrap, dock);
  const top = wrap.getBoundingClientRect().top - (parseFloat(wrap.style.paddingTop) || 0);
  const pageBottomGap = getWheelBottomGap(wrap);
  const viewportHeight = document.documentElement.clientHeight || window.innerHeight;
  const availableHeight = viewportHeight - top - pageBottomGap - dockClearance;
  const availableWidth = wrap.clientWidth;
  return computeWheelSize(availableWidth, availableHeight);
}

export function applyWheelWrapMetrics(wrap, known) {
  wrap.style.minHeight = "";
  wrap.style.paddingTop = "";
  wrap.style.paddingBottom = "";
  if (known) {
    wrap.style.paddingTop = known.dockClearance + "px";
    wrap.style.minHeight = (known.cssSize + known.dockClearance + WHEEL_VERTICAL_RESERVE) + "px";
    wrap._wheelMetrics = {cssSize: known.cssSize, dockClearance: known.dockClearance};
    return wrap._wheelMetrics;
  }
  const dock = getDockFor(wrap);
  const dockClearance = computeDockClearance(wrap, dock);
  wrap.style.paddingTop = dockClearance + "px";

  const top = wrap.getBoundingClientRect().top;
  const pageBottomGap = getWheelBottomGap(wrap);
  const viewportHeight = document.documentElement.clientHeight || window.innerHeight;
  const availableHeight = viewportHeight - top - pageBottomGap - dockClearance;
  const availableWidth = wrap.clientWidth;
  if (availableWidth < WHEEL_MIN_SIZE) {
    if (wrap._wheelMetrics) {
      wrap.style.paddingTop = wrap._wheelMetrics.dockClearance + "px";
      wrap.style.minHeight = (wrap._wheelMetrics.cssSize + wrap._wheelMetrics.dockClearance + WHEEL_VERTICAL_RESERVE) + "px";
      return wrap._wheelMetrics;
    }
    wrap.style.paddingTop = "";
    wrap.style.minHeight = "";
    return null;
  }
  const cssSize = computeWheelSize(availableWidth, availableHeight);
  const heightBudget = Math.max(0, viewportHeight - top - pageBottomGap);
  wrap.style.minHeight = Math.min(cssSize + dockClearance + WHEEL_VERTICAL_RESERVE, heightBudget) + "px";
  wrap._wheelMetrics = {cssSize, dockClearance};
  return wrap._wheelMetrics;
}
