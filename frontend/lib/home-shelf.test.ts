// What Home shows of the shelf (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ShelfNowRow, StockStatus } from "./shelf-now.ts";
import { homeShelf } from "./home-shelf.ts";

const NOW = new Date("2026-12-18T16:52:00+07:00");
const row = (skuId: string, status: StockStatus, units = 4): ShelfNowRow => ({ skuId, name: skuId, imageUrl: null, units, status, badge: null, notInView: null, check: null, seen: null });
const back = { sku_id: "Milk", store_id: "S1", type: "RESTOCKED" as const, at: "20261218-1645", level_before: 0, level_after: 4 };
const say = (plan: ShelfNowRow[], items = [] as (typeof back)[], old = false) => {
  const { rows, quiet, rest } = homeShelf(plan, items, NOW, old);
  return { rows: rows.map((r) => r.skuId), quiet, rest };
};

test("only what is short, and how many more there are", () => {
  assert.deepEqual(say([row("Milk", "OOS", 0), row("Original", "LOW", 2), row("A", "IN_STOCK"), row("B", "IN_STOCK")]), { rows: ["Milk", "Original"], quiet: null, rest: "2 more in stock" });
  assert.deepEqual(say([row("Milk", "OOS", 0)]), { rows: ["Milk"], quiet: null, rest: null });
});

test("nothing is short: one sentence; of an old reading it speaks of then", () => {
  const plan = [row("A", "IN_STOCK"), row("B", "IN_STOCK")];
  assert.deepEqual(say(plan), { rows: [], quiet: "All 2 products in stock.", rest: null });
  assert.equal(say(plan, [], true).quiet, "All 2 products were in stock at the last reading.");
  assert.equal(say([row("A", "IN_STOCK")]).quiet, "The one product is in stock.");
});

test("a product that has just come back stays in its place under the others for a while", () => {
  const plan = [row("Original", "LOW", 2), row("A", "IN_STOCK"), row("Milk", "IN_STOCK")];
  assert.deepEqual(say(plan, [back]), { rows: ["Original", "Milk"], quiet: null, rest: "1 more in stock" });
  assert.deepEqual(say(plan.slice(1), [back]), { rows: ["Milk"], quiet: "All 2 products in stock.", rest: null });
  assert.deepEqual(say(plan, [back], true).rows, ["Original"]); // nobody has looked since
});

test("a long list is cut and says what it leaves out", () => {
  const plan = (low: number) => [...Array.from({ length: low }, (_, i) => row(`L${i}`, "LOW", 1)), ...Array.from({ length: 33 }, (_, i) => row(`S${i}`, "IN_STOCK"))];
  assert.equal(say(plan(15)).rows.length, 12);
  assert.equal(say(plan(15)).rest, "3 more need a look, 33 more in stock");
  assert.equal(say(plan(14)).rows.length, 14); // one or two are not worth hiding
  assert.equal(say(plan(14)).rest, "33 more in stock");
});
