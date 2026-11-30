import { getLS, setLS } from "../../core/storage.js";
import { renderControlOnAllDocks } from "./dock-controls.js";
import { isReelMode } from "./spin-mode.js";

// ---- confetti effect ---------------------------------------------------
const CONFETTI_ENABLED_KEY = "filmroulette_confetti_enabled";
function loadConfettiEnabled() {
  const v = getLS(CONFETTI_ENABLED_KEY);
  return v === null ? true : v === "1";
}
function saveConfettiEnabled(v) {
  setLS(CONFETTI_ENABLED_KEY, v ? "1" : "0");
}
let confettiEnabled = loadConfettiEnabled();
export function isConfettiEnabled() { return confettiEnabled; }
let confettiJustToggled = false;

export function renderConfettiToggle(containerId) {
  const fxSection = document.getElementById(containerId.replace(/-confetti-toggle$/, "-fx-section"));
  if (fxSection) fxSection.classList.toggle("visible", isReelMode());

  const el = document.getElementById(containerId);
  if (!el) return;
  el.innerHTML = "";
  el.className = "confetti-toggle-wrap" + (isReelMode() ? " visible" : "");

  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "showcase-filter-btn" + (confettiEnabled ? " active" : "");
  btn.textContent = "🎊 Конфетти";
  btn.setAttribute("aria-pressed", confettiEnabled ? "true" : "false");
  if (confettiJustToggled) btn.classList.add("fx-toggle-pop");
  btn.onclick = () => {
    confettiEnabled = !confettiEnabled;
    saveConfettiEnabled(confettiEnabled);
    confettiJustToggled = true;
    renderControlOnAllDocks(renderConfettiToggle, "confetti-toggle");
    confettiJustToggled = false;
  };

  el.appendChild(btn);
}
