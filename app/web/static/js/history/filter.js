// Search, status and category filtering for the history panel. Pure — no DOM, no storage — so the rules
// can be tested on their own (tests/js/history-filter.test.mjs).

export const ALL_CATEGORIES = "all";
export const STATUS_ALL = "all";
export const STATUS_OPEN = "open"; // picked, not confirmed / turned into a sequel / deleted yet
export const STATUS_DONE = "done";

export function histKey(e) {
  return `${e.category}|${e.title}|${e.timestamp}`;
}

/** What happened to a pick, from the server's record or this browser's older one. */
export function entryOutcome(e, resolvedMap) {
  if (e.resolved_type) return {type: e.resolved_type, newTitle: e.resolved_new_title};
  return (resolvedMap && resolvedMap[histKey(e)]) || null;
}

/** Lower-case, and "ё" as "е", so a search for "елка" finds "Ёлка". */
export function normalizeText(s) {
  return String(s || "").toLocaleLowerCase("ru").replace(/ё/g, "е");
}

function queryWords(query) {
  return normalizeText(query).split(/\s+/).filter(Boolean);
}

/**
 * Entries that pass the category tab, the status filter and the search box,
 * each with its index in `items` (the row actions address entries by it). A
 * search matches when every word of it appears in the title or in the title a
 * sequel turned it into.
 *
 * @param {Array<{category: string, title: string, timestamp: number, resolved_type?: string|null, resolved_new_title?: string|null}>} items
 * @param {{category?: string, status?: string, query?: string}} filters
 * @param {Record<string, {type: string, newTitle?: string}>} [resolvedMap]
 * @returns {Array<{e: object, idx: number}>}
 */
export function filterHistory(items, {category = ALL_CATEGORIES, status = STATUS_ALL, query = ""} = {}, resolvedMap = {}) {
  const words = queryWords(query);
  const rows = [];
  items.forEach((e, idx) => {
    if (category !== ALL_CATEGORIES && e.category !== category) return;
    const outcome = entryOutcome(e, resolvedMap);
    if (status === STATUS_OPEN && outcome) return;
    if (status === STATUS_DONE && !outcome) return;
    if (words.length) {
      const haystack = normalizeText(`${e.title} ${(outcome && outcome.newTitle) || ""}`);
      if (!words.every((w) => haystack.includes(w))) return;
    }
    rows.push({e, idx});
  });
  return rows;
}

/**
 * Where the search words sit in `text`, as merged [start, end) ranges, for
 * highlighting. Empty when the text changes length once normalized (so the
 * positions could not be trusted).
 */
export function matchRanges(text, query) {
  const words = queryWords(query);
  const hay = normalizeText(text);
  if (!words.length || hay.length !== String(text).length) return [];
  const ranges = [];
  for (const w of words) {
    for (let at = hay.indexOf(w); at !== -1; at = hay.indexOf(w, at + w.length)) {
      ranges.push([at, at + w.length]);
    }
  }
  ranges.sort((a, b) => a[0] - b[0]);
  const merged = [];
  for (const r of ranges) {
    const last = merged[merged.length - 1];
    if (last && r[0] <= last[1]) last[1] = Math.max(last[1], r[1]);
    else merged.push([...r]);
  }
  return merged;
}

/**
 * `text` as HTML with the search words wrapped in <mark>. `escape` is applied to
 * every piece, so the result is safe to assign to innerHTML.
 */
export function highlightHtml(text, query, escape) {
  const ranges = matchRanges(text, query);
  if (!ranges.length) return escape(text);
  let html = "";
  let from = 0;
  for (const [start, end] of ranges) {
    html += escape(text.slice(from, start)) + `<mark>${escape(text.slice(start, end))}</mark>`;
    from = end;
  }
  return html + escape(text.slice(from));
}
