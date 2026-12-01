import { uiState } from "../../core/state.js";
import { getLS, setLS } from "../../core/storage.js";
import { renderCatSelect } from "../../core/cat-select.js";
import { DOCK_PREFIXES, renderAllDockControls } from "./dock-controls.js";
import { resetSpinResult } from "./spin-category.js";
import { loadWheel } from "../wheel/loader.js";

// ---- spin mode (classic / wheel) -----------------------------------------
const SPIN_MODE_KEY = "filmroulette_spin_mode";
function loadSpinMode() {
  const v = getLS(SPIN_MODE_KEY);
  return v === "wheel" || v === "strip" ? v : "classic";
}
function saveSpinMode(mode) {
  setLS(SPIN_MODE_KEY, mode);
}
const SPIN_MODE_OPTIONS = [["classic", "🎲 Классика"], ["wheel", "🎡 Колесо"], ["strip", "🎞️ Лента"]];
export let spinMode = loadSpinMode();

// "wheel" and "strip" both draw an idle preview and animate a spin; "classic"
// is just the card. Settings that only make sense for an animated spin (speed,
// sound, confetti) key off this instead of comparing against one mode.
export function isReelMode() { return spinMode !== "classic"; }

// The strip keeps its settings in a bar above the tape on wide screens (see the
// .spin-section--strip rules in spin-wheel.css), so the layout has to know which
// mode is active. Idempotent: called on every dock render.
function applySpinModeLayout() {
  const section = document.getElementById("spin-section");
  if (section) section.classList.toggle("spin-section--strip", spinMode === "strip");
}

// A dropdown (same one as the category picker) rather than a pill row: three
// modes with emoji labels no longer fit comfortably across the narrow dock.
export function renderSpinModeToggle(containerId) {
  applySpinModeLayout();
  renderCatSelect(containerId, {
    options: SPIN_MODE_OPTIONS,
    value: spinMode,
    label: "Режим рулетки",
    onChange: (value) => {
      spinMode = value;
      saveSpinMode(value);
      for (const prefix of DOCK_PREFIXES) renderAllDockControls(prefix);

      requestAnimationFrame(async () => {
        const wheel = await loadWheel();
        wheel.resetWheelWraps();
        wheel.syncSpinResultClearance();

        if (uiState.currentCardData) return;

        if (uiState.currentView !== "spin") return;
        if (isReelMode()) wheel.showIdleWheel(uiState.spinCat);
        else resetSpinResult();
      });
    },
  });
}
