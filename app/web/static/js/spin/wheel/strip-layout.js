import { getDockFor } from "./wheel-constants.js";

// Where the horizontal roulette ("Лента") sits on the page and how big its
// cards are: pure measurement plus the wrap's padding/size variables, shared by
// the strip itself and by its loading placeholder.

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
export const STRIP_GAP = 10;
export const STRIP_PAD_Y = 18;
// ---- layout ---------------------------------------------------------------

// Pure measurement (nothing here depends on the wrap's own padding), so it can
// be called on every resize to decide whether a rebuild is needed.
//
// The strip is as long as the page allows and centred on the page both ways.
// The fixed dock only matters if it would actually collide with the strip's
// resting position: when the dock is collapsed (or the window is tall) the
// strip simply runs under it at full length; otherwise it either narrows to
// stay beside the dock or, if that leaves it too short, drops below the dock.
export function measureStrip(wrap) {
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
