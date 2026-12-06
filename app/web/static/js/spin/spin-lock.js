import { showToast } from "../core/toast.js";
import { errorHtml } from "../core/utils.js";
import { SPIN_COOLDOWN_SECONDS, spinCooldown } from "./settings/dock-controls.js";

// Who may press "Крутить" right now: the server-imposed cooldown (and its
// button animation), the lock that freezes the dock while a spin is running,
// and the error path that feeds a 429 back into the cooldown.

let dockLocked = false;

// Freezes the dock's controls for the length of a spin. The mute button and
// the panel's expand/collapse toggle stay live: both are harmless mid-spin.
export function setDockLocked(locked) {
  dockLocked = locked;
  const dock = document.querySelector("#spin-section .spin-controls-dock");
  if (dock) {
    dock.querySelectorAll("button, input").forEach((el) => {
      if (el.classList.contains("wheel-mute-btn") || el.classList.contains("spin-settings-toggle")) return;
      el.disabled = locked;
    });
  }
  applySpinButtonLockState();
}

function applySpinButtonLockState() {
  const btn = document.getElementById("spin-btn");
  if (btn) btn.disabled = dockLocked || isSpinCoolingDown();
}

export function isSpinCoolingDown() {
  return spinCooldown.until > Date.now();
}

export function applySpinCooldown(seconds) {
  const until = Date.now() + seconds * 1000;
  if (until <= spinCooldown.until) return;
  spinCooldown.until = until;
  startSpinCooldownAnim(seconds);
}

function startSpinCooldownAnim(seconds) {
  const spinBtn = document.getElementById("spin-btn");
  clearTimeout(spinCooldown.timer);
  if (!spinBtn) return;
  spinBtn.disabled = true;
  spinBtn.classList.remove("wipe");
  spinBtn.style.setProperty("--cooldown-duration", seconds + "s");
  void spinBtn.offsetWidth;
  spinBtn.classList.add("cooldown-anim", "wipe");
  spinCooldown.timer = setTimeout(() => {
    spinBtn.classList.remove("wipe");
    applySpinButtonLockState();
  }, seconds * 1000);
}

// A 429 puts the previous result back and starts the cooldown the server
// asked for; anything else replaces the result with the error.
export function handleSpinError(e, result, prevHtml) {
  if (e.status === 429) {
    result.innerHTML = prevHtml;
    const m = e.message.match(/[\d.]+/);
    applySpinCooldown(m ? parseFloat(m[0]) : SPIN_COOLDOWN_SECONDS);
    showToast(e.message, "fail");
  } else {
    result.innerHTML = errorHtml(e);
  }
}
