// The rows of the shelf's list (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { countsTwoKinds, shownRows } from "./shelf-list.ts";

const plan = (short: number, stocked: number) => [...Array.from({ length: stocked }, () => ({ status: "IN_STOCK" })), ...Array.from({ length: short }, () => ({ status: "LOW" }))];
const shape = (short: number, stocked: number, all = false) => {
  const { rows, long, hidden } = shownRows(plan(short, stocked), all);
  return { low: rows.findLastIndex((r) => r.status === "LOW") + 1, rows: rows.length, long, hidden };
};

test("what needs a look stands first", () => {
  assert.deepEqual(shape(2, 3), { low: 2, rows: 5, long: false, hidden: 0 });
  assert.deepEqual(shape(0, 5), { low: 0, rows: 5, long: false, hidden: 0 });
  assert.deepEqual(shape(12, 0), { low: 12, rows: 12, long: false, hidden: 0 });
});

test("over 12 products what is in stock waits behind a button, and a full shelf still shows a few", () => {
  assert.deepEqual(shape(14, 33), { low: 14, rows: 14, long: true, hidden: 33 });
  assert.deepEqual(shape(14, 33, true), { low: 14, rows: 47, long: true, hidden: 0 });
  assert.deepEqual(shape(0, 47), { low: 0, rows: 5, long: true, hidden: 42 });
  assert.deepEqual(shape(14, 0), { low: 14, rows: 14, long: false, hidden: 0 });
});

test("two kinds joined by a plus in brackets are one count", () => {
  assert.equal(countsTwoKinds("Milk 180ml (Có đường + Ít đường)"), true);
  assert.equal(countsTwoKinds("Milk 180ml (A+B)"), true);
  assert.equal(countsTwoKinds("Slide Sour Cream & Onion 150g"), false);
  assert.equal(countsTwoKinds("Vitamin A + D milk"), false);
  assert.equal(countsTwoKinds("Yoghurt (B12+)"), false);
});
