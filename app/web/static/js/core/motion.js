// Motion helpers shared by every animated part of the UI.

// The person's "reduce motion" setting; read live so a change applies at once.
export function reducedMotion() {
  return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
}

// rAF is paused in background tabs, so an animation that has to finish there
// (a spin that ends while the tab is hidden) falls back to a timer instead.
export function scheduleFrame(cb) {
  return document.hidden
    ? { timeoutId: setTimeout(() => cb(performance.now()), 16) }
    : { rafId: requestAnimationFrame(cb) };
}

export function cancelFrame(handle) {
  if (!handle) return;
  if (handle.rafId != null) cancelAnimationFrame(handle.rafId);
  if (handle.timeoutId != null) clearTimeout(handle.timeoutId);
}
