import { api } from "../core/api.js";
import { imgSrc } from "../core/utils.js";
import { switchView } from "../core/views.js";
import { pauseHomeMarquee, renderHomeMarquee, resumeHomeMarquee, syncMarqueeSize } from "./marquee.js";

// Home screen ("Афиша"): a running poster marquee (see marquee.js) built from
// the user's own lists, plus a quick action to jump into the roulette.

export let homeLoaded = false;
let homeLoading = false;

export async function loadHome() {
  if (homeLoading) return;
  const block = document.getElementById("home-collection-block");

  if (!homeLoaded) {
    homeLoading = true;
    try {
      const data = await api("/api/home/collection");
      renderHomeMarquee(data.posters || []);
      setHeroBackdrop(data.posters || []);
      homeLoaded = true;
    } catch (e) {
      // Left unloaded, so the next visit to the screen tries again instead of
      // staying empty until the page is reloaded.
      block.style.display = "none";
    } finally {
      homeLoading = false;
    }
  } else {
    syncMarqueeSize();
  }
  resumeHomeMarquee();
}

// Picks one poster from the collection at random as a blurred hero backdrop
// (css/home.css handles the blur/gradient via --hero-backdrop). Left unset
// if there's no collection yet, so the hero just shows its plain gradient.
function setHeroBackdrop(posters) {
  if (!posters.length) return;
  const hero = document.querySelector(".home-hero");
  if (!hero) return;
  const pick = posters[Math.floor(Math.random() * posters.length)];
  if (pick && pick.poster_url) hero.style.setProperty("--hero-backdrop", `url("${imgSrc(pick.poster_url)}")`);
}

// Backgrounding the browser tab (not just switching in-app views) leaves
// #home-section visible/active — nothing calls pauseHomeMarquee/
// resumeHomeMarquee for that case, so the animation timeline keeps
// ticking on real wall-clock time while the tab is hidden. Most browsers
// stop actually rendering frames while hidden but don't freeze that
// timeline, so the moment the tab is shown again the marquee snaps
// forward to wherever the elapsed real time says it should be — the
// jerk. Route tab visibility through the same currentTime-based
// pause/resume the in-app view switch already uses, so it looks
// stopped the whole time instead of catching up in one jump.
document.addEventListener("visibilitychange", () => {
  const section = document.getElementById("home-section");
  if (!homeLoaded || !section || !section.classList.contains("active")) return;
  if (document.hidden) pauseHomeMarquee();
  else resumeHomeMarquee();
});

document.getElementById("home-roulette-btn").onclick = () => switchView("spin");
