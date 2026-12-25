import { test } from "node:test";
import assert from "node:assert/strict";
import type { ApiModelProduct, ApiModelTrust } from "./api-types";
import { productRows } from "./model-products.ts";

const names = { hot: "Slide Hot & Spicy 160g", bbq: "Slide Barbecue 150g", milk: "TH true MILK Sữa Tươi 180ml" };

const product = (over: Partial<ApiModelProduct>): ApiModelProduct => ({
  sku: "hot", on_the_shelf_plan: true, of: 200, right: 150, missed: 40, called: {}, days: 5, by_day: {}, ...over,
});

const trust = (said: ApiModelTrust["said_0_but_it_was_there"]) => ({ said_0_but_it_was_there: said }) as ApiModelTrust;

const rows = (products: ApiModelProduct[], t: ApiModelTrust | null = trust({}), groups: { key: string }[] = []) =>
  productRows({ products, trust: t, sku_names: names, groups: groups as never })!;

test("a large sample is a count with its share, a smaller one only a count of so many", () => {
  assert.deepEqual(rows([product({})])[0].right, { text: "150", share: "75%" });
  assert.deepEqual(rows([product({ of: 62, right: 48 })])[0].right, { text: "48 of 62", share: null });
  assert.deepEqual(rows([product({ of: 200, right: 150, days: 2 })])[0].right, { text: "150 of 200", share: null });
  assert.equal(rows([product({ of: 1456 })])[0].units, "1,456");
});

test("a product that was at 0 a whole day is written day by day, without the days it was not there", () => {
  const p = product({ sku: "milk", by_day: { "2026-12-11": [0, 9], "2026-12-10": [8, 8], "2026-12-12": [0, 0] } });
  assert.deepEqual(rows([p], trust({}), [{ key: "all_day:milk" }])[0].right, {
    text: "10 Dec 8 of 8 · 11 Dec 0 of 9",
    share: null,
  });
});

test("what it was called instead is named shortly, most first, with the total", () => {
  assert.deepEqual(rows([product({ called: { bbq: 2, milk: 5 } })])[0].called, { total: 7, text: "TH true MILK 5, Barbecue 2" });
  assert.deepEqual(rows([product({})])[0].called, { total: 0, text: "none" });
});

test("said 0: how often it was there, never said 0, or not known", () => {
  const two = [product({}), product({ sku: "bbq" })];
  assert.deepEqual(rows(two, trust({ hot: [11, 13] })).map((r) => r.zero), ["11 of 13 times", "never said 0"]);
  assert.equal(rows([product({})], trust({ hot: [0, 1] }))[0].zero, "0 of 1 time");
  assert.equal(rows([product({})], null)[0].zero, "not known");
});

test("the name is the full one, the model's label where none is known; a product off the plan is marked", () => {
  const [a, b] = rows([product({}), product({ sku: "other", on_the_shelf_plan: false })]);
  assert.equal(a.name, "Slide Hot & Spicy 160g");
  assert.equal(a.offPlan, false);
  assert.equal(b.name, "other");
  assert.equal(b.offPlan, true);
});

test("without products there are no rows", () => {
  assert.equal(productRows({ products: null, trust: null, sku_names: {}, groups: null }), null);
});
