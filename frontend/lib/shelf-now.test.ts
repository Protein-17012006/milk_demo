import assert from "node:assert/strict";
import { test } from "node:test";
import {
  firstBays,
  firstRows,
  frameLegend,
  needsLook,
  noneRated,
  notInViewText,
  shelfNowRows,
  shelfNowSummary,
  stockStatusLabel,
  summaryParts,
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
  assert.deepEqual(shelfNowSummary(rows), { products: 5, units: 12, out: 1, toCheck: 0, low: 2, notInView: 0, inStock: 2 });
});

test("no plan, or an older backend without the fields, gives no rows", () => {
  assert.deepEqual(shelfNowRows([]), []);
  assert.deepEqual(shelfNowRows([{ sku_id: "A", sku_name: "A", image_url: null, unit_count: 4 }]), []);
  assert.deepEqual(shelfNowSummary([]), { products: 0, units: 0, out: 0, toCheck: 0, low: 0, notInView: 0, inStock: 0 });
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

test("the four stock words", () => {
  assert.equal(stockStatusLabel("OOS"), "Out of stock");
  assert.equal(stockStatusLabel("LOW"), "Low");
  assert.equal(stockStatusLabel("IN_STOCK"), "In stock");
  assert.equal(stockStatusLabel("NOT_IN_VIEW"), "Not in view");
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

test("the summary leaves products not in view out of the units and counts them", () => {
  const rows = shelfNowRows([p("Cheese", 5, "IN_STOCK"), p("TH", 6, "NOT_IN_VIEW")]);
  assert.deepEqual(shelfNowSummary(rows), { products: 2, units: 5, out: 0, toCheck: 0, low: 0, notInView: 1, inStock: 1 });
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
  assert.deepEqual(firstBays(rows, true), needsLook(rows));
  assert.equal(firstBays(rows, false), rows);
  assert.equal(firstBays(rows.filter((r) => r.status === "IN_STOCK"), true).length, 5);
});

test("Reliability is said once when no product is rated", () => {
  const rated = (badge: "low" | "insufficient") => shelfNowRows([{ ...p("A", 3, "IN_STOCK"), reliability: { badge } }]);
  assert.equal(noneRated(rated("insufficient")), true);
  assert.equal(noneRated([...rated("insufficient"), ...rated("low")]), false);
  assert.equal(noneRated(shelfNowRows([p("A", 3, "IN_STOCK")])), false); // an older backend rates nothing and is not quoted
  assert.equal(noneRated([]), false);
});

test("a product counted 0 that the camera saw again is one to check, not one out of stock", () => {
  const check = { outAt: "2026-12-18T06:35:00+07:00", seenAt: "2026-12-18T16:35:28+07:00", lately: true };
  const long = { ...check, lately: false }; // seen hours ago: told, but out of stock
  const rows = shelfNowRows([p("Milk", 0, "OOS"), p("Cheese", 0, "OOS"), p("Hot", 3, "IN_STOCK")], (one) => (one.sku_id === "Milk" ? check : one.sku_id === "Cheese" ? long : null));
  assert.deepEqual(rows.map((r) => r.seen), [long, check, null]);
  assert.deepEqual(rows.map((r) => [r.name, r.status, r.check]), [["Cheese", "OOS", null], ["Milk", "OOS", check], ["Hot", "IN_STOCK", null]]);
  assert.deepEqual(shelfNowSummary(rows), { products: 3, units: 3, out: 1, toCheck: 1, low: 0, notInView: 0, inStock: 1 });
  assert.deepEqual(summaryParts(shelfNowSummary(rows)).map((part) => part.text), ["3 units", "1 out of stock", "1 to check", "1 in stock"]);
  assert.equal(stockStatusLabel("OOS", true), "Check the shelf");
  assert.equal(stockStatusLabel("OOS"), "Out of stock");
  assert.deepEqual(needsLook(rows).map((r) => r.name), ["Cheese", "Milk"]);
});
