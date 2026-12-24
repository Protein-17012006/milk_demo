// Unit tests for one product's place on the drawn shelf (run: npm test).
import { test } from "node:test";
import assert from "node:assert/strict";
import { bayWidth, countsTwoKinds, shelfGroups, shelfSize, standing } from "./shelf-bay.ts";

test("every unit is drawn up to 8; from 9 on it is 7 and the rest in figures", () => {
  assert.deepEqual(standing(0), { drawn: 0, more: 0 });
  assert.deepEqual(standing(3), { drawn: 3, more: 0 });
  assert.deepEqual(standing(8), { drawn: 8, more: 0 });
  assert.deepEqual(standing(9), { drawn: 7, more: 2 });
  assert.deepEqual(standing(24), { drawn: 7, more: 17 });
});

test("a count that makes no sense draws nothing", () => {
  assert.deepEqual(standing(-1), { drawn: 0, more: 0 });
  assert.deepEqual(standing(Number.NaN), { drawn: 0, more: 0 });
});

test("two kinds joined by a plus in brackets are one count", () => {
  assert.equal(countsTwoKinds("Milk 180ml (Có đường + Ít đường)"), true);
  assert.equal(countsTwoKinds("Milk 180ml (A+B)"), true);
  assert.equal(countsTwoKinds("Slide Sour Cream & Onion 150g"), false);
  assert.equal(countsTwoKinds("Vitamin A + D milk"), false);
  assert.equal(countsTwoKinds("Yoghurt (B12+)"), false);
});

test("a long plan is drawn at a smaller scale", () => {
  assert.equal(shelfSize(5), "roomy");
  assert.equal(shelfSize(8), "roomy");
  assert.equal(shelfSize(9), "close");
});

test("the bays are narrow while no product has more than 5 units, and do not change from 9 to 10", () => {
  assert.equal(bayWidth([0, 2, 5]), "narrow");
  assert.equal(bayWidth([]), "narrow");
  assert.equal(bayWidth([0, 6]), "wide");
  assert.equal(bayWidth([9]), bayWidth([10]));
});

const plan = (short: number, stocked: number) => [...Array.from({ length: short }, () => ({ status: "LOW" })), ...Array.from({ length: stocked }, () => ({ status: "IN_STOCK" }))];
const shape = (short: number, stocked: number, all = false) => {
  const { groups, long, hidden } = shelfGroups(plan(short, stocked), all);
  return { groups: groups.map((g) => [g.heading ?? "", g.rows.length]), long, hidden };
};

test("what needs a look stands first, what is in stock under one word", () => {
  assert.deepEqual(shape(2, 3), { groups: [["", 2], ["In stock", 3]], long: false, hidden: 0 });
  assert.deepEqual(shape(0, 5), { groups: [["In stock", 5]], long: false, hidden: 0 });
  assert.deepEqual(shape(12, 0), { groups: [["", 12]], long: false, hidden: 0 });
});

test("over 12 products what is in stock waits behind a button, and a full shelf still shows a few", () => {
  assert.deepEqual(shape(14, 33), { groups: [["", 14]], long: true, hidden: 33 });
  assert.deepEqual(shape(14, 33, true), { groups: [["", 14], ["In stock", 33]], long: true, hidden: 0 });
  assert.deepEqual(shape(0, 47), { groups: [["In stock", 5]], long: true, hidden: 42 });
  assert.deepEqual(shape(14, 0), { groups: [["", 14]], long: false, hidden: 0 });
});
