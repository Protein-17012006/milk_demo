// A whole period in one sentence, and product by product (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiKpiResponse, ApiShelfEvent } from "./api-types";
import { periodLine, productTally, tableNote } from "./period-line.ts";

const NOW = new Date("2026-12-18T16:43:00+07:00");
const READ = "2026-12-18T16:40:29+07:00";
const kpi = (over: Partial<ApiKpiResponse> = {}): ApiKpiResponse =>
  ({
    osa: { value: 0.7253, previous: 0.8648, blocked_reason: null },
    restock_rate: { units_per_day: 8.8, previous_units_per_day: 13.8, change_pct: -36.2, measured_days: 14, blocked_reason: null },
    period: { oos_started: 41, avg_units: 10.7 },
    ...over,
  }) as ApiKpiResponse;
const osa = (value: number | null, previous: number | null, blocked_reason: "no_checks" | "no_hours" | null = null) => ({ value, previous, blocked_reason });
const line = (k: ApiKpiResponse, days = 14, category = "", now = NOW) => {
  const { period, text } = periodLine(k, { days, category }, READ, now);
  return period ? `${period}: ${text}` : text;
};

test("one sentence with the dates it is compared with, and no judgement", () => {
  assert.equal(line(kpi()), "Last 14 days: in stock 72.5% of opening hours, 14 points lower than 21 Nov to 4 Dec. Ran out 41 times.");
  assert.equal(line(kpi({ osa: osa(0.8023, 0.6452), restock_rate: undefined, period: { oos_started: 6, avg_units: 1 } }), 7), "Last 7 days: in stock 80.2% of opening hours, 15.7 points higher than 5 to 11 Dec. Ran out 6 times.");
  assert.equal(line(kpi({ osa: osa(0.8033, 0.944), period: { oos_started: 1, avg_units: 1 } }), 1), "Today so far: in stock 80.3% of opening hours, 14.1 points lower than yesterday up to this hour. Ran out once.");
});

test("a category is named, and none out of stock is said in words", () => {
  assert.equal(line(kpi({ osa: osa(1, 1), period: { oos_started: 0, avg_units: 1 } }), 14, "Snacks"), "Snacks, last 14 days: in stock 100% of opening hours, the same as 21 Nov to 4 Dec. Nothing ran out.");
});

test("days nobody measured are said: the share is of the others", () => {
  const some = kpi({ restock_rate: { units_per_day: 8, previous_units_per_day: null, change_pct: null, measured_days: 8, blocked_reason: null } });
  assert.match(line(some), /^Last 14 days, measured on 8: in stock 72\.5%/);
  assert.match(line(some, 1), /^Today so far: in stock/);
});

test("without a number of the period before it says so", () => {
  assert.equal(line(kpi({ osa: osa(0.7823, null) }), 90), "Last 90 days, measured on 14: in stock 78.2% of opening hours. No number for 22 Jun to 19 Sep to compare with. Ran out 41 times.");
});

test("a period without a reading says why, never a dash", () => {
  const none = kpi({ osa: osa(null, null, "no_checks") });
  assert.equal(line(none, 14, "", new Date("2027-01-02T09:00:00+07:00")), "No reading in the last 14 days. The last was at 16:40, 18 Dec.");
  assert.equal(line(none, 14, "Milk"), "Milk, last 14 days: nothing was measured for this choice.");
  assert.match(line(kpi({ osa: osa(null, null, "no_hours") })), /Opening hours are not set/);
  assert.equal(line(kpi({ osa: undefined })), "Last 14 days: how often products were in stock is not known. Ran out 41 times.");
});

const ev = (sku_name: string, type: ApiShelfEvent["type"], n = 1) => Array.from({ length: n }, () => ({ sku_id: sku_name, sku_name, type }));

test("product by product, the one that ran out most first; restocks and drops are not in it", () => {
  const { rows, out, low } = productTally([...ev("Hot", "LOW_STOCK", 9), ...ev("Milk", "OOS", 2), ...ev("Cheese", "OOS", 2), ...ev("Cheese", "LOW_STOCK", 3), ...ev("Sour", "RESTOCKED", 4), ...ev("Sour", "DEPLETED")]);
  assert.deepEqual(rows.map((r) => [r.name, r.out, r.low]), [["Cheese", 2, 3], ["Milk", 2, 0], ["Hot", 0, 9], ["Sour", 0, 0]]);
  assert.deepEqual([out, low], [4, 12]);
});

test("the table never passes for whole when it is not", () => {
  assert.equal(tableNote({ complete: true, out: 41, oldest: "20261205-0650" }, 41), null);
  assert.equal(tableNote({ complete: false, out: 30, oldest: "20261207-0940" }, 41), "Not all changes are read: this table goes back to 7 Dec.");
  assert.equal(tableNote({ complete: true, out: 40, oldest: "20261205-0650" }, 41), "The changes add up to 40 times, the figure below says 41.");
  assert.equal(tableNote({ complete: true, out: 40, oldest: null }, null), null);
});
