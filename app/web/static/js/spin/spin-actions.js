import { renderCard } from "../card/card-render.js";
import { apiPost } from "../core/api.js";
import { reducedMotion } from "../core/motion.js";
import { skeletonCardHtml } from "../core/skeleton.js";
import { isRandomSpin, uiState } from "../core/state.js";
import { showToast } from "../core/toast.js";
import { fadeIn, fadeOut } from "../core/transitions.js";
import { isAutoWatchEnabled } from "./settings/auto-watch-toggle.js";
import { isConfettiEnabled } from "./settings/confetti-toggle.js";
import { SPIN_COOLDOWN_SECONDS } from "./settings/dock-controls.js";
import { spinMode } from "./settings/spin-mode.js";
import { spinSpeedSeconds } from "./settings/spin-speed.js";
import { randomFilterParams } from "./settings/random-filters.js";
import { isWeightedMode } from "./settings/weighted-mode.js";
import { applySpinCooldown, handleSpinError, isSpinCoolingDown, setDockLocked } from "./spin-lock.js";
import { spinPlan } from "./spin-plan.js";
import { loadWheel } from "./wheel/loader.js";

// Spin flow orchestration: classic + wheel/strip spins and button wiring.
// The cooldown and dock lock live in spin-lock.js, the "who won" maths in
// spin-plan.js.

const WHEEL_WRAP_ID = "spin-wheel-wrap";

const AUTO_WATCH_OPEN_DELAY_SEC = 3;
let autoWatchOpenInterval = null;
let autoWatchOpenToken = 0;

function cancelAutoWatchOpen() {
  clearInterval(autoWatchOpenInterval);
  autoWatchOpenInterval = null;
  autoWatchOpenToken++;
}

function scheduleAutoWatchOpen(data, result) {
  if (!data || !data.watch_link || !result) return;
  if (!isAutoWatchEnabled()) return;
  const hint = result.querySelector(".auto-watch-hint");
  const textEl = hint && hint.querySelector(".auto-watch-hint-text");

  const token = ++autoWatchOpenToken;
  let secondsLeft = AUTO_WATCH_OPEN_DELAY_SEC;
  const renderCountdown = () => {
    if (textEl) textEl.textContent = `Автооткрытие сайта через ${secondsLeft} с`;
  };
  renderCountdown();

  clearInterval(autoWatchOpenInterval);
  autoWatchOpenInterval = setInterval(() => {
    if (token !== autoWatchOpenToken) { clearInterval(autoWatchOpenInterval); return; }
    secondsLeft--;
    if (secondsLeft > 0) { renderCountdown(); return; }

    clearInterval(autoWatchOpenInterval);
    if (uiState.currentCardData !== data) return; // safety net
    const win = window.open(data.watch_link, "_blank", "noopener");
    if (textEl) textEl.textContent = "";
    if (!win) showToast("Не удалось открыть вкладку — разрешите всплывающие окна", "fail");
  }, 1000);
}

// The "Рандом" wheel's filters ride along only on random spins.
function spinBody(isRandom) {
  return isRandom ? {weighted: isWeightedMode(), ...randomFilterParams()} : {weighted: isWeightedMode()};
}

// One request for both modes; the card it returns is what the rest of the page
// (re-roll, confirm, auto-open) works from.
async function requestSpin(cat, isRandom) {
  const endpoint = isRandom ? "/api/random-spin" : `/api/${cat}/spin`;
  const data = await apiPost(endpoint, spinBody(isRandom));
  uiState.currentCardData = data;
  return data;
}

// Two frames: the first lays the new nodes out, the second paints them, so the
// spin starts from what is on screen instead of from a frame that never showed.
const nextPaint = () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));

// Builds the roulette from the response and plays the spin; resolves with the
// wheel's canvas (null for the strip) once it has stopped on the winner.
async function playSpin(wheel, wrap, stripMode, plan) {
  const ms = Math.round(spinSpeedSeconds * 1000);
  if (stripMode) {
    // Reuses the idle strip when the pool is unchanged, so the cards on
    // screen keep sliding instead of being rebuilt.
    wheel.buildStrip(WHEEL_WRAP_ID, plan.pool, plan.posters, {skipEnter: true, weights: plan.weights});
    await nextPaint();
    await wheel.spinStripTo(wrap, plan.winnerIndex, ms);
    return null;
  }
  const canvas = wheel.buildWheel(WHEEL_WRAP_ID, plan.pool, plan.weights, plan.posters);
  await nextPaint();
  await wheel.spinWheelTo(canvas, plan.pool.length, plan.winnerIndex, ms);
  return canvas;
}

async function doWheelSpin(cat, isRandom) {
  if (isSpinCoolingDown()) return;
  cancelAutoWatchOpen();
  const wheel = await loadWheel();
  wheel.primeWheelAudio();
  const result = resultEl();
  const prevResultHtml = result.innerHTML;
  const wrap = document.getElementById(WHEEL_WRAP_ID);
  const stripMode = spinMode === "strip";
  const prevWrapHtml = wrap.innerHTML;
  const prevWrapDisplay = wrap.style.display;

  applySpinCooldown(SPIN_COOLDOWN_SECONDS);
  setDockLocked(true);
  result.innerHTML = "";
  wrap.classList.remove("wheel-done");
  wrap.style.display = "flex";
  // The same metrics-aware placeholder the tab shows when it first opens, so
  // it comes out the size of the real wheel (the bare markup guesses from CSS).
  wheel.prepIdleWheelSkeleton(cat);

  try {
    const data = await requestSpin(cat, isRandom);
    // The placeholder above marks the wrap as settling, which hides everything
    // but the placeholder. This flow builds the roulette itself rather than
    // going through the idle path that lifts that, so lift it here or the
    // spin would play out on an invisible wheel.
    wrap.classList.remove("wheel-wrap--settling");

    const plan = spinPlan(data);
    const canvas = await playSpin(wheel, wrap, stripMode, plan);
    if (isConfettiEnabled()) wheel.fireWheelConfetti(WHEEL_WRAP_ID);

    // Landing: pop the roulette, dim the losers and glow the winner, hold, then
    // morph it into the result card (View Transitions when available).
    wrap.classList.add("wheel-done");
    if (stripMode) await wheel.highlightStripWinner(wrap);
    else await wheel.highlightWheelWinner(canvas, plan.winnerIndex);
    await swapWheelForCard(wheel, wrap, result, data);
    scheduleAutoWatchOpen(data, result);
  } catch (e) {
    wrap.classList.remove("wheel-wrap--settling");
    const liveStrip = stripMode && wrap._strip && wrap.contains(wrap._strip.track);
    if (liveStrip) {
      // The idle strip is still mounted under the placeholder; putting the old
      // markup back would orphan the nodes the strip points at.
      const skel = wrap.querySelector(".wheel-settle-skeleton");
      if (skel) skel.remove();
    } else {
      wrap.innerHTML = prevWrapHtml;
      wrap.style.display = prevWrapDisplay;
    }
    wheel.updateWheelScrollLock();
    handleSpinError(e, result, prevResultHtml);
  } finally {
    setDockLocked(false);
  }
}

// Replaces the wheel with the rendered card. With the View Transitions API
// the wheel holder and the card poster share `view-transition-name: spin-hero`
// (see spin-wheel.css / buttons-cards.css), so the browser animates one into
// the other. Falls back to the old fade when the API is missing.
async function swapWheelForCard(wheel, wrap, result, data) {
  const clearWheel = () => {
    wrap.style.display = "none";
    wrap.innerHTML = "";
    wrap.classList.remove("wheel-done");
    wheel.updateWheelScrollLock();
  };
  const showCard = () => {
    result.innerHTML = renderCard(data);
    announceSpinResult(data);
  };
  // View Transitions are held until the tab is visible again, which is exactly
  // the block this function exists to avoid when the spin finished in the
  // background; the plain fade below already tolerates a hidden tab.
  if (!reducedMotion() && !document.hidden && typeof document.startViewTransition === "function") {
    document.documentElement.classList.add("vt-spin-landing");
    try {
      const vt = document.startViewTransition(() => {
        clearWheel();
        showCard();
        result.style.opacity = "1";
      });
      vt.ready.catch(() => {}); // see runViewTransition in core/transitions.js
      await vt.finished;
    } catch (e) {
      // startViewTransition rejects if a transition was interrupted; the DOM
      // update itself still ran.
    } finally {
      document.documentElement.classList.remove("vt-spin-landing");
    }
    return;
  }
  clearWheel();
  await fadeOut(result);
  showCard();
  fadeIn(result);
}

// Tells screen readers what the spin landed on. Cleared first, then set on a
// later tick, so landing on the same title twice in a row is announced again.
export function announceSpinResult(data) {
  const el = document.getElementById("spin-announcer");
  if (!el || !data || !data.title) return;
  el.textContent = "";
  setTimeout(() => { el.textContent = `Выпало: ${data.title}`; }, 60);
}

export function resultEl() {
  return document.getElementById("spin-result");
}

async function doClassicSpin(cat, isRandom) {
  if (isSpinCoolingDown()) return;
  cancelAutoWatchOpen();
  const result = resultEl();
  const prevHtml = result.innerHTML;
  result.innerHTML = skeletonCardHtml();
  applySpinCooldown(SPIN_COOLDOWN_SECONDS);
  setDockLocked(true);
  try {
    const data = await requestSpin(cat, isRandom);
    await fadeOut(result);
    result.innerHTML = renderCard(data);
    announceSpinResult(data);
    fadeIn(result);
    scheduleAutoWatchOpen(data, result);
  } catch (e) {
    handleSpinError(e, result, prevHtml);
  } finally {
    setDockLocked(false);
  }
}

// One entry point for the one roulette: the picked category decides whether
// this is a random spin or a per-category one.
export function doSpin() {
  const isRandom = isRandomSpin();
  const cat = isRandom ? null : uiState.spinCat;
  return spinMode === "classic" ? doClassicSpin(cat, isRandom) : doWheelSpin(cat, isRandom);
}

document.addEventListener("click", (e) => {
  if (e.target.closest("#spin-btn")) doSpin();
});
