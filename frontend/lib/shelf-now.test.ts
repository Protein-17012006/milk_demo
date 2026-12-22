import assert from "node:assert/strict";
import { test } from "node:test";
import {
  dataUnits,
  firstRows,
  frameLegend,
  needsLook,
  noneRated,
  namesText,
  notInViewNote,
  notInViewText,
  outOfStockNowText,
  shelfNowRows,
  shelfNowSummary,
  splitByPlan,
  stockStatusLabel,
  summaryParts,
  updatedText,
} from "./shelf-now.ts";

const p = (
  sku_id: string,
  unit_count: number,
  stock_status: "OOS" | "LOW" | "IN_STOCK" | "NOT_IN_VIEW" | null,
  in_shelf_plan = true
) => ({
  sku_id,
  sku_name: sku_id,
  image_url: null,
  unit_count,
  in_shelf_plan,
  stock_status,
  ...(stock_status === "NOT_IN_VIEW"
    ? { not_in_view: { since: "2026-11-28T12:15:00+07:00", last_units: unit_count, last_at: "2026-11-28T12:10:00+07:00" } }
    : {}),
});

test("the table lists the plan's products, the ones that need attention first", () => {
  const rows = shelfNowRows([
    p("Sour", 6, "IN_STOCK"),
    p("Hot", 2, "LOW"),
    p("Vinamilk", 0, null, false),
    p("TH", 0, "OOS"),
    p("Cheese", 3, "IN_STOCK"),
    p("Original", 1, "LOW"),
  ]);
  assert.deepEqual(
    rows.map((r) => [r.name, r.units, r.status]),
    [
      ["TH", 0, "OOS"],
      ["Original", 1, "LOW"],
      ["Hot", 2, "LOW"],
      ["Cheese", 3, "IN_STOCK"],
      ["Sour", 6, "IN_STOCK"],
    ]
  );
  assert.deepEqual(shelfNowSummary(rows), { products: 5, units: 12, out: 1, low: 2, notInView: 0, inStock: 2 });
});

test("no plan, or an older backend without the fields, gives no rows", () => {
  assert.deepEqual(shelfNowRows([]), []);
  assert.deepEqual(shelfNowRows([{ sku_id: "A", sku_name: "A", image_url: null, unit_count: 4 }]), []);
  assert.deepEqual(shelfNowSummary([]), { products: 0, units: 0, out: 0, low: 0, notInView: 0, inStock: 0 });
});

test("a row carries the product's photo and reliability badge", () => {
  const [row] = shelfNowRows([
    {
      ...p("Cheese", 3, "IN_STOCK"),
      image_url: "/images/products/slide-cheese-145g.png",
      reliability: { badge: "low" },
    },
  ]);
  assert.equal(row.imageUrl, "/images/products/slide-cheese-145g.png");
  assert.equal(row.badge, "low");
  assert.equal(shelfNowRows([p("Hot", 2, "LOW")])[0].badge, null);
});

test("labels and the update line", () => {
  assert.equal(stockStatusLabel("OOS"), "Out of stock");
  assert.equal(stockStatusLabel("LOW"), "Low");
  assert.equal(stockStatusLabel("IN_STOCK"), "In stock");
  const now = new Date("2026-11-26T13:40:00Z"); // 20:40 on 26/11 in UTC+7
  assert.equal(updatedText("2026-11-26T15:45:23+07:00", now), "Updated at 15:45");
  assert.equal(updatedText("2026-11-25T21:58:02+07:00", now), "Updated at 21:58 on 25/11");
  assert.equal(updatedText(null, now), null);
  assert.equal(namesText([]), "");
  assert.equal(namesText(["A"]), "A");
  assert.equal(namesText(["A", "B"]), "A and B");
  assert.equal(namesText(["A", "B", "C", "D"]), "A, B and 2 more");
});

test("products off the plan are set apart", () => {
  const items = [
    { id: 1, inShelfPlan: true },
    { id: 2, inShelfPlan: false },
    { id: 3, inShelfPlan: true },
  ];
  assert.deepEqual(splitByPlan(items), { onPlan: [items[0], items[2]], offPlan: [items[1]] });
});

test("the shelf photo's legend: one colour per product that has boxes", () => {
  const legend = frameLegend([
    {
      sku_name: "Cheese",
      boxes: [
        [1, 2, 3, 4],
        [5, 6, 7, 8],
      ],
    },
    { sku_name: "Gone", boxes: [] },
    { sku_name: "Hot", boxes: [[9, 9, 9, 9]] },
  ]);
  assert.deepEqual(
    legend.map((l) => [l.name, l.count]),
    [
      ["Cheese", 2],
      ["Hot", 1],
    ]
  );
  assert.notEqual(legend[0].color, legend[1].color);
});

test("a product not in view comes after low stock and before in stock", () => {
  const rows = shelfNowRows([p("Cheese", 3, "IN_STOCK"), p("TH", 6, "NOT_IN_VIEW"), p("Hot", 2, "LOW"), p("Sour", 0, "OOS")]);
  assert.deepEqual(
    rows.map((r) => r.status),
    ["OOS", "LOW", "NOT_IN_VIEW", "IN_STOCK"]
  );
  assert.deepEqual(rows[2].notInView, { since: "2026-11-28T12:15:00+07:00", lastUnits: 6, lastAt: "2026-11-28T12:10:00+07:00" });
  assert.equal(rows[0].notInView, null);
});

test("a row not in view carries no number in data-units, for the checks that read the table", () => {
  const [th, cheese] = shelfNowRows([p("TH", 6, "NOT_IN_VIEW"), p("Cheese", 3, "IN_STOCK")]);
  assert.equal(dataUnits(th), ""); // its 6 is the last reading, not today's stock
  assert.equal(dataUnits(cheese), "3");
  assert.equal(dataUnits(shelfNowRows([p("Sour", 0, "OOS")])[0]), "0");
});

test("the summary leaves products not in view out of the units and counts them", () => {
  const rows = shelfNowRows([p("Cheese", 5, "IN_STOCK"), p("TH", 6, "NOT_IN_VIEW")]);
  assert.deepEqual(shelfNowSummary(rows), { products: 2, units: 5, out: 0, low: 0, notInView: 1, inStock: 1 });
});

test("a product not in view reads Not in view", () => {
  assert.equal(stockStatusLabel("NOT_IN_VIEW"), "Not in view");
});

test("the out-of-stock card claims stock only for the products in view", () => {
  const summary = (out: number, notInView: number) => ({ products: 5, units: 9, out, low: 1, notInView, inStock: 4 - out - notInView });
  assert.equal(outOfStockNowText(summary(0, 0), []), "Every product on the plan has stock.");
  // a product not in view may have run out unseen
  assert.equal(outOfStockNowText(summary(0, 1), []), "Every product in view has stock.");
  assert.equal(outOfStockNowText(summary(1, 1), ["Slide Cheese 145g"]), "Slide Cheese 145g");
  assert.equal(outOfStockNowText(summary(3, 0), ["A", "B", "C"]), "A, B and 1 more");
});

test("not in view says since when and what was seen last", () => {
  const now = new Date("2026-11-28T06:20:00Z"); // 13:20 in UTC+7
  assert.equal(
    notInViewText({ since: "2026-11-28T12:15:00+07:00", lastUnits: 6, lastAt: "2026-11-28T12:10:00+07:00" }, now),
    "since 12:15 · last seen 6 at 12:10"
  );
  assert.equal(
    notInViewText({ since: "2026-11-28T12:15:00+07:00", lastUnits: 0, lastAt: "2026-11-28T12:10:00+07:00" }, now),
    "since 12:15 · was out of stock at 12:10"
  );
  assert.equal(
    notInViewText({ since: "2026-11-27T20:00:00+07:00", lastUnits: 3, lastAt: "2026-11-27T19:55:00+07:00" }, now),
    "since 20:00, 27 Nov · last seen 3 at 19:55, 27 Nov"
  );
  assert.equal(notInViewText({ since: "2026-11-28T12:15:00+07:00", lastUnits: null, lastAt: null }, now), "since 12:15");
});

test("a card of a product not in view says since when, and when its frame was read", () => {
  const now = new Date("2026-11-28T06:20:00Z"); // 13:20 on 28/11 in UTC+7
  const since = "2026-11-28T12:15:00+07:00"; // from the shelf state
  // the frame and its boxes are the product's latest reading: their time is the reading's capture time
  assert.equal(
    notInViewNote(since, 8, "2026-11-28T12:10:29+07:00", now),
    "Not in view since 12:15. The frame and its 8 boxes are from 12:10, when it was last seen.",
  );
  // counted 0 at the last checks before the move: the reading that has boxes is older than those checks
  assert.equal(
    notInViewNote(since, 1, "2026-11-28T11:32:04+07:00", now),
    "Not in view since 12:15. The frame and its 1 box are from 11:32, when it was last seen.",
  );
  assert.equal(
    notInViewNote("2026-11-27T20:00:00+07:00", 3, "2026-11-27T19:55:41+07:00", now),
    "Not in view since 20:00 on 27/11. The frame and its 3 boxes are from 19:55 on 27/11, when it was last seen.",
  );
  assert.equal(notInViewNote(since, 0, "2026-11-28T12:10:29+07:00", now), "Not in view since 12:15.");
  assert.equal(notInViewNote(since, 3, null, now), "Not in view since 12:15.");
  assert.equal(notInViewNote(since, 3, "—", now), "Not in view since 12:15."); // a card whose reading is not in yet
});

const texts = (rows: Parameters<typeof shelfNowSummary>[0]) => summaryParts(shelfNowSummary(rows)).map((part) => part.text);

test("the summary line names only what there is", () => {
  const rows = shelfNowRows([p("TH", 0, "OOS"), p("Hot", 2, "LOW"), p("A", 3, "IN_STOCK"), p("B", 3, "IN_STOCK"), p("C", 4, "IN_STOCK")]);
  assert.deepEqual(texts(rows), ["12 units", "1 out of stock", "1 low", "3 in stock"]);
  assert.deepEqual(texts(shelfNowRows([p("A", 1, "LOW"), p("TH", 6, "NOT_IN_VIEW")])), ["1 unit", "1 low", "1 not in view"]);
  assert.deepEqual(texts(shelfNowRows([p("A", 4, "IN_STOCK"), p("B", 5, "IN_STOCK")])), ["9 units", "all 2 products in stock"]);
  assert.deepEqual(texts(shelfNowRows([p("A", 4, "IN_STOCK")])), ["4 units", "1 in stock"]);
  assert.deepEqual(
    summaryParts(shelfNowSummary(rows)).map((part) => [part.key, part.n]),
    [["units", 12], ["out", 1], ["low", 1], ["in-stock", 3]]
  );
});

test("Home lists what needs a look; the Dashboard folds only products in stock", () => {
  const many = [
    ...Array.from({ length: 3 }, (_, i) => p(`Out ${i}`, 0, "OOS")),
    p("Away", 2, "NOT_IN_VIEW"),
    ...Array.from({ length: 10 }, (_, i) => p(`Stock ${i}`, 5, "IN_STOCK")),
  ];
  const rows = shelfNowRows(many);
  assert.deepEqual(needsLook(rows).map((r) => r.name), ["Out 0", "Out 1", "Out 2", "Away"]);
  assert.equal(firstRows(rows, 12).length, 12);
  assert.equal(firstRows(rows, 2).length, 4); // a product that needs a look is never folded away
  assert.equal(firstRows(rows.slice(0, 5), 12).length, 5);
});

test("Reliability is said once when no product is rated", () => {
  const rated = (badge: "low" | "insufficient") => shelfNowRows([{ ...p("A", 3, "IN_STOCK"), reliability: { badge } }]);
  assert.equal(noneRated(rated("insufficient")), true);
  assert.equal(noneRated([...rated("insufficient"), ...rated("low")]), false);
  assert.equal(noneRated(shelfNowRows([p("A", 3, "IN_STOCK")])), false); // an older backend rates nothing and is not quoted
  assert.equal(noneRated([]), false);
});
