// Which titles the horizontal roulette ("Лента") shows, and in what order.
// No DOM in here: just the sequence the tape is cut from (runs of cards sized by
// weight in "По весу" mode), the positions that keep it continuous across a
// resize, and the filler that runs ahead of a spin.

// ---- weighted tape ----------------------------------------------------------
// In "По весу" mode the tape is laid out like the wheel's segments: every title
// owns a run of identical cards, and the run is longer the higher the title
// sits in the list, so the odds can be read straight off the tape. The server
// still picks the winner by the real weights; this only shapes what the viewer
// sees. The tape is one cyclic sequence (`seq`, heaviest titles first) of pool
// indices; every card remembers its position in it, so the idle drift and the
// spin simply walk along the sequence. With equal odds `seq` is just 0..n-1.
const STRIP_BLOCK_MAX = 6; // cards in the run of the heaviest title

export function buildTape(n, weights) {
  const identity = { seq: Array.from({ length: n }, (_, i) => i), start: null, count: null };
  if (!Array.isArray(weights) || weights.length !== n) return identity;
  const w = weights.map((x) => Math.max(0, Number(x) || 0));
  const max = Math.max(...w);
  if (!(max > 0) || w.every((x) => x === w[0])) return identity; // equal odds: no bias
  const order = w.map((_, i) => i).sort((a, b) => w[b] - w[a] || a - b);
  const seq = [];
  const start = new Array(n);
  const count = new Array(n);
  for (const i of order) {
    const c = Math.max(1, Math.min(STRIP_BLOCK_MAX, Math.round((w[i] / max) * STRIP_BLOCK_MAX)));
    start[i] = seq.length;
    count[i] = c;
    for (let k = 0; k < c; k++) seq.push(i);
  }
  return { seq, start, count };
}

export const wrapPos = (p, len) => ((p % len) + len) % len;

export function sameList(a, b) {
  if (!a && !b) return true;
  return Array.isArray(a) && Array.isArray(b) && a.length === b.length && a.every((v, i) => v === b[i]);
}

// The previous tape's sequence positions around the card under the marker,
// 2 * half + 1 of them; whatever the old tape did not reach simply continues
// along the sequence.
export function keptSequence(prev, strip, half) {
  const len = strip.seq.length;
  const out = new Array(2 * half + 1).fill(null);
  for (let i = -half; i <= half; i++) {
    const j = prev.currentIdx + i;
    if (j >= 0 && j < prev.pos.length) out[i + half] = prev.pos[j];
  }
  const first = out.findIndex((v) => v != null);
  if (first < 0) return null;
  for (let k = first - 1; k >= 0; k--) out[k] = wrapPos(out[k + 1] - 1, len);
  for (let k = first + 1; k < out.length; k++) {
    if (out[k] == null) out[k] = wrapPos(out[k - 1] + 1, len);
  }
  return out;
}

export function shuffledFiller(n, count, avoid) {
  const out = [];
  let last = avoid;
  while (out.length < count) {
    const order = Array.from({ length: n }, (_, i) => i);
    for (let i = n - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [order[i], order[j]] = [order[j], order[i]];
    }
    for (const idx of order) {
      if (n > 1 && idx === last) continue; // no identical neighbours
      out.push(idx);
      last = idx;
      if (out.length === count) break;
    }
  }
  return out;
}
