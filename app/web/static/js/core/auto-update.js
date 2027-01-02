// Reload a tab that is still running an older deploy. A pinned tab can live
// for weeks, or come back from session restore with a stored page, so
// nothing else would make it ask the server for the new one.

const RELOADED_FOR_KEY = "filmroulette_reloaded_for";

const current = document.querySelector('meta[name="app-version"]')?.getAttribute("content");
let checking = false;

function isTyping() {
  const el = document.activeElement;
  return (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement) && el.value !== "";
}

async function reloadIfOutdated() {
  if (checking || document.visibilityState !== "visible") return;
  checking = true;
  try {
    const resp = await fetch("/api/version", {cache: "no-store"});
    if (!resp.ok) return;
    const {version} = await resp.json();
    // Don't throw away a half-typed title; the next check will reload.
    if (!version || version === current || isTyping()) return;
    // At most one reload per version, so a proxy that keeps serving an old
    // page can't cause a reload loop.
    if (sessionStorage.getItem(RELOADED_FOR_KEY) === version) return;
    sessionStorage.setItem(RELOADED_FOR_KEY, version);
    location.reload();
  } catch {
    // Offline or mid-deploy: try again on the next check.
  } finally {
    checking = false;
  }
}

document.addEventListener("visibilitychange", reloadIfOutdated);
window.addEventListener("focus", reloadIfOutdated);
window.addEventListener("pageshow", reloadIfOutdated);
window.addEventListener("online", reloadIfOutdated);
