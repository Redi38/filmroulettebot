import { skeletonWheelHtml } from "../../core/skeleton.js";
import { spinMode } from "../settings/spin-mode.js";
import { applyWheelWrapMetrics } from "./layout.js";
import { applyStripWrapMetrics, syncStripSkeleton } from "./strip-layout.js";
import { wheelLayoutQuietFor } from "./viewport.js";

// The loading placeholder shown while a wheel or strip is being fetched and
// laid out, and its hand-over to the real thing: the placeholder appears,
// follows the layout until it has stopped moving, then gives way.

const WHEEL_LAYOUT_READY_TIMEOUT_MS = 1500;
const WHEEL_LAYOUT_QUIET_MS = 200;
export const WHEEL_SKELETON_MIN_MS = 450;

export function awaitWheelLayoutReady(onTick) {
  return new Promise((resolve) => {
    const started = performance.now();
    const check = () => {
      if (onTick) onTick();
      const ready = document.body.classList.contains("dock-ready")
        && wheelLayoutQuietFor() >= WHEEL_LAYOUT_QUIET_MS;
      if (ready || performance.now() - started > WHEEL_LAYOUT_READY_TIMEOUT_MS) {
        resolve();
        return;
      }
      requestAnimationFrame(check);
    };
    requestAnimationFrame(check);
  });
}

export function prepIdleWheelSkeleton(cat) {
  const wrap = document.getElementById("spin-wheel-wrap");
  if (!wrap || wrap.querySelector(".wheel-settle-skeleton")) return;
  const stripMode = spinMode === "strip";
  wrap.classList.toggle("wheel-wrap--strip", stripMode);
  const hadWheel = !!wrap.querySelector(stripMode ? ".strip-holder" : ".wheel-canvas");
  if (!hadWheel) {
    wrap.innerHTML = "";
    wrap.classList.remove("wheel-done");
    wrap.style.display = "flex";
    if (stripMode) applyStripWrapMetrics(wrap);
    else if (wrap._wheelMetrics) applyWheelWrapMetrics(wrap, wrap._wheelMetrics);
    else applyWheelWrapMetrics(wrap);
    const result = document.getElementById("spin-result");
    if (result) result.innerHTML = "";
  } else if (stripMode) {
    // The strip is about to be re-laid out from the current viewport (the
    // mobile toolbar may have collapsed since it was built), so the
    // placeholder has to start from the same numbers.
    applyStripWrapMetrics(wrap);
  }
  wrap.classList.add("wheel-wrap--settling");
  mountWheelSettleSkeleton(wrap, {animate: !hadWheel});
  wrap._wheelSkeletonShownAt = performance.now();
}

// Whatever sits above the wheel or strip (dock, chips, fonts) can still move
// after the first measurement; keep the placeholder on the live numbers so the
// real thing does not land at another size or place when it replaces it.
export function resyncSettleSkeleton(wrap) {
  if (!wrap.isConnected || wrap.style.display === "none") return;
  const skel = wrap.querySelector(".wheel-settle-skeleton");
  if (!skel) return;
  if (spinMode === "strip") {
    applyStripWrapMetrics(wrap);
    syncStripSkeleton(wrap);
    return;
  }
  const metrics = applyWheelWrapMetrics(wrap);
  if (metrics) sizeWheelSkeleton(skel, metrics);
}

function sizeWheelSkeleton(skel, metrics) {
  skel.style.top = metrics.dockClearance + "px";
  const disc = skel.querySelector(".skel-wheel-disc");
  if (disc) { disc.style.width = metrics.cssSize + "px"; disc.style.height = metrics.cssSize + "px"; }
}

export function mountWheelSettleSkeleton(wrap, opts) {
  if (typeof skeletonWheelHtml !== "function") return;
  const animate = !!(opts && opts.animate);
  const skel = document.createElement("div");
  skel.className = "wheel-settle-skeleton";
  skel.innerHTML = skeletonWheelHtml();
  const group = skel.querySelector(".skel-wheel-wrap");
  if (group && !animate) group.style.animation = "none";
  const metrics = wrap._wheelMetrics;
  if (wrap.classList.contains("wheel-wrap--strip")) {
    // Sized by --strip-w/--strip-h from applyStripWrapMetrics (see spin-wheel.css).
    syncStripSkeleton(wrap, skel);
  } else if (metrics) {
    sizeWheelSkeleton(skel, metrics);
  }
  wrap.appendChild(skel);
}

export function revealSettledWheel(wrap) {
  wrap.classList.remove("wheel-wrap--settling");
  const skel = wrap.querySelector(".wheel-settle-skeleton");
  if (skel) skel.remove();
  wrap._wheelSkeletonShownAt = null;
  const holder = wrap.querySelector(".wheel-holder, .strip-holder");
  if (!holder) return;
  requestAnimationFrame(() => {
    requestAnimationFrame(() => holder.classList.remove("wheel-holder--enter", "strip-holder--enter"));
  });
}
