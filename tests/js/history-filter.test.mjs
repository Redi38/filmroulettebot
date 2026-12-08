// Run with: npm run test:js   (Node's built-in test runner, no dependencies)
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  ALL_CATEGORIES, STATUS_ALL, STATUS_DONE, STATUS_OPEN,
  entryOutcome, filterHistory, highlightHtml, histKey, matchRanges, normalizeText,
} from "../../app/web/static/js/history/filter.js";

const entry = (category, title, timestamp, resolved_type = null, resolved_new_title = null) =>
  ({category, title, timestamp, resolved_type, resolved_new_title});

const ITEMS = [
  entry("movies", "Матрица", 100),
  entry("movies", "Матрица: Перезагрузка", 90, "sequel", "Матрица: Революция"),
  entry("movies", "Ёлки", 80),
  entry("movies", "Побег из Шоушенка", 70, "delete"),
  entry("series", "Тьма", 60),
  entry("cartoons", "Вольт", 50),
];
const titles = (rows) => rows.map(({e}) => e.title);
const run = (filters, resolved = {}) => filterHistory(ITEMS, filters, resolved);

test("normalizeText ignores case and treats ё as е", () => {
  assert.equal(normalizeText("ЁЛКА"), "елка");
  assert.equal(normalizeText(null), "");
});

test("no filters returns everything, with indexes into the original list", () => {
  const rows = run({});
  assert.equal(rows.length, ITEMS.length);
  assert.deepEqual(rows.map((r) => r.idx), [0, 1, 2, 3, 4, 5]);
});

test("the category tab keeps original indexes (row actions address entries by them)", () => {
  const rows = run({category: "series"});
  assert.deepEqual(titles(rows), ["Тьма"]);
  assert.equal(rows[0].idx, 4);
  assert.equal(run({category: ALL_CATEGORIES}).length, ITEMS.length);
});

test("search is case-insensitive and finds ё with е", () => {
  assert.deepEqual(titles(run({query: "МАТРИЦА"})), ["Матрица", "Матрица: Перезагрузка"]);
  assert.deepEqual(titles(run({query: "елк"})), ["Ёлки"]);
});

test("every word of the search has to match, in any order", () => {
  assert.deepEqual(titles(run({query: "перезагрузка матрица"})), ["Матрица: Перезагрузка"]);
  assert.deepEqual(titles(run({query: "матрица тьма"})), []);
});

test("a sequel can be found by the title it became", () => {
  assert.deepEqual(titles(run({query: "революция"})), ["Матрица: Перезагрузка"]);
});

test("blank search is no search", () => {
  assert.equal(run({query: "   "}).length, ITEMS.length);
});

test("status filter: open means no outcome yet, done means some outcome", () => {
  assert.deepEqual(titles(run({status: STATUS_OPEN})), ["Матрица", "Ёлки", "Тьма", "Вольт"]);
  assert.deepEqual(titles(run({status: STATUS_DONE})), ["Матрица: Перезагрузка", "Побег из Шоушенка"]);
  assert.equal(run({status: STATUS_ALL}).length, ITEMS.length);
});

test("an outcome stored only in this browser counts too", () => {
  const resolved = {[histKey(ITEMS[0])]: {type: "delete"}};
  assert.deepEqual(entryOutcome(ITEMS[0], resolved), {type: "delete"});
  assert.ok(!titles(run({status: STATUS_OPEN}, resolved)).includes("Матрица"));
  assert.ok(titles(run({status: STATUS_DONE}, resolved)).includes("Матрица"));
});

test("category, status and search combine", () => {
  assert.deepEqual(titles(run({category: "movies", status: STATUS_DONE, query: "побег"})), ["Побег из Шоушенка"]);
  assert.deepEqual(titles(run({category: "series", query: "побег"})), []);
});

test("matchRanges merges touching and overlapping hits and skips empty queries", () => {
  assert.deepEqual(matchRanges("Матрица", "мат рица"), [[0, 7]]);  // touching
  assert.deepEqual(matchRanges("Матрица", "мат три"), [[0, 5]]);   // overlapping
  assert.deepEqual(matchRanges("Ма-Ма", "ма"), [[0, 2], [3, 5]]);  // apart
  assert.deepEqual(matchRanges("Матрица", ""), []);
  assert.deepEqual(matchRanges("Ёлки", "елк"), [[0, 3]]);
});

test("highlightHtml wraps hits in <mark> and escapes everything", () => {
  const escape = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  assert.equal(highlightHtml("Матрица", "три", escape), "Ма<mark>три</mark>ца");
  assert.equal(highlightHtml("A <b> & C", "b", escape), "A &lt;<mark>b</mark>&gt; &amp; C");
  assert.equal(highlightHtml("Матрица", "", escape), "Матрица");
});
