// Which rows a new reading lights up (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { readingNews } from "./reading-news.ts";
import type { StockStatus } from "./shelf-now.ts";

const rows = (...states: StockStatus[]) => states.map((status, i) => ({ skuId: "ABCDEFG"[i], status }));

test("ran out, went low and back again are news, in the order of the shelf", () => {
  assert.deepEqual(readingNews(rows("IN_STOCK", "IN_STOCK", "OOS", "LOW", "OOS"), rows("OOS", "LOW", "IN_STOCK", "OOS", "LOW")), ["A", "B", "C", "D", "E"]);
  assert.deepEqual(readingNews(rows("IN_STOCK", "IN_STOCK"), rows("LOW", "OOS").reverse()), ["B", "A"]);
});

test("a number that moves, one more unit, and a place that was or is not in view are no news", () => {
  assert.deepEqual(readingNews(rows("IN_STOCK", "LOW", "OOS"), rows("IN_STOCK", "LOW", "OOS")), []);
  assert.deepEqual(readingNews(rows("LOW"), rows("IN_STOCK")), []);
  assert.deepEqual(readingNews(rows("NOT_IN_VIEW", "IN_STOCK"), rows("OOS", "NOT_IN_VIEW")), []);
  assert.deepEqual(readingNews([], rows("OOS")), []);
});
