// The changes of the shelf in words (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiShelfEvent } from "./api-types";
import {
  accuracyText,
  changesByDay,
  changeText,
  changeTime,
  changeWord,
  confirmText,
  earlierText,
  foldEvents,
  gapStartText,
  gapText,
  isAlert,
  levels,
  momentText,
  openFolds,
  tallies,
  unitsSince,
} from "./changes.ts";

const e = (type: ApiShelfEvent["type"], delta: number, after: number, duration?: number) => ({
  type,
  delta,
  level_after: after,
  duration_min: duration,
});

test("each kind of change in words", () => {
  assert.equal(changeText(e("LOW_STOCK", -6, 2)), "Low: 2 left");
  assert.equal(changeText(e("OOS", -6, 0)), "Out of stock");
  assert.equal(changeText(e("DEPLETED", -4, 8)), "Dropped by 4: 8 left");
  assert.equal(changeText(e("RESTOCKED", 16, 24)), "Restocked by 16: now 24");
  assert.equal(changeText(e("RESTOCKED", 16, 24, 80)), "Restocked by 16: now 24 after 80 min out of stock");
});

test("the time of a change, with the date on another day", () => {
  const now = new Date("2026-12-23T10:00:00+07:00");
  assert.equal(changeTime({ at: "20261218-1415" }, now), "14:15, 18 Dec");
  assert.equal(changeTime({ at: "20261223-0915" }, now), "09:15");
});

test("an event after a gap says when the shelf was not seen", () => {
  assert.equal(gapText({ after_gap: true, gap_from: "20261123-2025", gap_to: "20261124-0845" }), "between 20:30, 23 Nov and 08:45 (not measured)");
  // days apart: the start says its day; the end is the day of the change, written just before
  assert.equal(
    gapText({ after_gap: true, gap_from: "20261218-1645", gap_to: "20261223-0600" }),
    "between 16:50, 18 Dec and 06:00 (not measured)"
  );
  assert.equal(gapText({ after_gap: true, gap_from: "20261222-2355", gap_to: "20261223-0600" }), "between 00:00 and 06:00 (not measured)");
  assert.equal(gapText({}), null);
  assert.equal(gapText({ after_gap: true }), null);
});

const item = (sku_id: string, type: string, at: string, store_id = "S1") => ({ store_id, sku_id, type, at });

test("repeats of one product fold into the newest; another type in between keeps them apart", () => {
  const folds = foldEvents([
    item("Cheese", "LOW_STOCK", "20261218-1500"),
    item("Original", "LOW_STOCK", "20261218-1400"),
    item("Cheese", "LOW_STOCK", "20261218-1300"),
    item("Cheese", "RESTOCKED", "20261218-1200"),
    item("Cheese", "LOW_STOCK", "20261218-1100"),
  ]);
  assert.deepEqual(
    folds.map((f) => [f.head.sku_id, f.head.at.slice(9), f.earlier.map((x) => x.at.slice(9))]),
    [["Cheese", "1500", ["1300"]], ["Original", "1400", []], ["Cheese", "1200", []], ["Cheese", "1100", []]]
  );
  assert.equal(foldEvents([item("A", "OOS", "20261218-1200"), item("A", "OOS", "20261218-1100", "S2")]).length, 2);
  assert.equal(earlierText(0), null);
  assert.equal(earlierText(3), "+3 earlier");
});

test("a repeat of another day keeps its own row, so nobody reads yesterday as quiet", () => {
  // 17 and 18 Dec 2026: Hot & Spicy ran low on both days, and the row of the 18th had taken the ones of the 17th along
  const folds = foldEvents([
    item("Hot", "LOW_STOCK", "20261218-1440"),
    item("Hot", "LOW_STOCK", "20261218-0750"),
    item("Hot", "LOW_STOCK", "20261217-1940"),
    item("Hot", "LOW_STOCK", "20261217-0750"),
  ]);
  assert.deepEqual(folds.map((f) => [f.head.at, f.earlier.length]), [["20261218-1440", 1], ["20261217-1940", 1]]);
});

test("the changes of each day, newest day first", () => {
  const days = changesByDay([
    item("Hot", "LOW_STOCK", "20261218-1440"),
    item("Cheese", "RESTOCKED", "20261218-0925"),
    item("Hot", "LOW_STOCK", "20261218-0750"),
    item("Hot", "LOW_STOCK", "20261217-1940"),
  ]);
  assert.deepEqual(
    days.map((d) => [d.day, d.folds.map((f) => [f.head.sku_id, f.earlier.length])]),
    [["2026-12-18", [["Hot", 1], ["Cheese", 0]]], ["2026-12-17", [["Hot", 0]]]]
  );
  assert.deepEqual(changesByDay([]), []);
});

test("a restock is not an alert", () => {
  assert.deepEqual(
    (["OOS", "LOW_STOCK", "DEPLETED", "RESTOCKED"] as const).map((type) => isAlert({ type })),
    [true, true, true, false]
  );
});

test("what the answers are for, and how many are still needed", () => {
  assert.equal(confirmText(3), "Your answers show how often alerts are right (3 of 10 needed).");
  assert.equal(confirmText(10), "Your answers show how often alerts are right.");
});

test("how often alerts are right is said from 10 answers on", () => {
  assert.equal(accuracyText({ value: 0.7, n: 10 }), "Alerts confirmed right: 7 of 10");
  assert.equal(accuracyText({ value: null, n: 9 }), null);
  assert.equal(accuracyText(undefined), null);
});

test("the number before and after a change, or nothing when it is not told", () => {
  assert.deepEqual(levels({ level_before: 3, level_after: 2 }), { before: 3, after: 2 });
  assert.deepEqual(levels({ level_before: 0, level_after: 0 }), { before: 0, after: 0 });
  assert.equal(levels({ level_after: 2 }), null);
});

test("a change with its two numbers beside it says only what kind it is", () => {
  assert.equal(changeWord({ type: "LOW_STOCK" }), "Low");
  assert.equal(changeWord({ type: "RESTOCKED" }), "Restocked");
});

test("a change after a gap says in few words from when nobody measured", () => {
  assert.equal(gapStartText({ at: "20261218-0635", after_gap: true, gap_from: "20261217-2050" }), "not measured from 20:55, 17 Dec");
  assert.equal(gapStartText({ at: "20261218-1500", after_gap: true, gap_from: "20261218-1210" }), "not measured from 12:15");
  assert.equal(gapStartText({ at: "20261218-1500" }), null);
});

// 18 Dec 2026: the page counted in the 20 newest changes and said "+3 earlier" where there were 6
test("how many earlier ones a day has is counted in every change read, and says when that is not all of them", () => {
  const day = Array.from({ length: 25 }, (_, i) => item("Hot", "LOW_STOCK", `20261218-${String(2000 - i * 5).padStart(4, "0")}`));
  const [fold] = foldEvents(day);
  assert.equal(earlierText(fold.earlier.length), "+24 earlier");
  assert.equal(earlierText(fold.earlier.length, true), "+24 or more earlier");
  assert.equal(earlierText(0, true), null);
});

test("on a day that was not read to its end only the oldest row of each product can still grow", () => {
  const folds = foldEvents([
    item("Cheese", "LOW_STOCK", "20261218-1500"),
    item("Cheese", "RESTOCKED", "20261218-1400"),
    item("Hot", "LOW_STOCK", "20261218-1300"),
  ]);
  assert.deepEqual([...openFolds(folds, true)].map((f) => f.head.at.slice(9)), ["1400", "1300"]);
  assert.equal(openFolds(folds, false).size, 0);
});

test("a day in one line for each product, what is missing first", () => {
  const of = (sku_name: string, type: ApiShelfEvent["type"], times = 1) => Array.from({ length: times }, () => ({ sku_id: sku_name, sku_name, type }));
  assert.deepEqual(
    tallies([...of("Sour", "RESTOCKED", 3), ...of("Sour", "DEPLETED"), ...of("Cheese", "LOW_STOCK", 3), ...of("Hot", "LOW_STOCK", 9), ...of("TH", "OOS")]).map((t) => [t.name, t.words.join(", ")]),
    [["TH", "Out of stock"], ["Hot", "Low ×9"], ["Cheese", "Low ×3"], ["Sour", "Dropped, Restocked ×3"]]
  );
  assert.deepEqual(tallies([]), []);
});

const moved = (at: string, type: ApiShelfEvent["type"], level_after: number, more = {}) => ({ sku_id: "A", store_id: "S1", at, type, level_after, ...more });
const RUNNING = new Date("2026-12-18T16:43:00+07:00");
const READ = "2026-12-18T16:40:29+07:00";

test("a product that ran out or went low says when, or when it was found so", () => {
  const out = { skuId: "A", status: "OOS", units: 0 } as const;
  const low = { skuId: "A", status: "LOW", units: 2 } as const;
  assert.equal(momentText(out, [moved("20261218-0635", "OOS", 0)], READ, RUNNING), "ran out 06:35");
  assert.equal(momentText(out, [moved("20261218-0635", "OOS", 0, { after_gap: true })], READ, RUNNING), "found empty 06:35");
  assert.equal(momentText(low, [moved("20261218-1515", "LOW_STOCK", 2), moved("20261218-0915", "LOW_STOCK", 1)], READ, RUNNING), "went low 15:15");
  assert.equal(momentText(low, [moved("20261218-1515", "LOW_STOCK", 2, { after_gap: true })], READ, RUNNING), "found low 15:15");
  // six days later the same reading is still the last one
  assert.equal(momentText(low, [moved("20261218-1515", "LOW_STOCK", 2)], READ, new Date("2026-12-24T21:40:00+07:00")), "went low 15:15, 18 Dec");
});

test("no time is said across days nobody measured, for another number, or for a product that is there", () => {
  const low = { skuId: "A", status: "LOW", units: 2 } as const;
  const wentLow = moved("20261218-1515", "LOW_STOCK", 2);
  // the camera is back after six days and reads the same 2: nobody knows about the days between
  assert.equal(momentText(low, [wentLow], "2026-12-24T21:41:00+07:00", new Date("2026-12-24T21:43:00+07:00")), null);
  assert.equal(momentText({ ...low, units: 1 }, [wentLow], READ, RUNNING), null);
  assert.equal(momentText(low, [moved("20261218-1515", "RESTOCKED", 2)], READ, RUNNING), null);
  assert.equal(momentText({ skuId: "A", status: "IN_STOCK", units: 3 }, [moved("20261218-1515", "RESTOCKED", 3)], READ, RUNNING), null);
  assert.equal(momentText(low, [], READ, RUNNING), null);
  assert.equal(momentText(low, [wentLow], null, RUNNING), null);
  // the number is that of two stores together
  assert.equal(momentText(low, [wentLow, { ...wentLow, store_id: "S2", at: "20261218-1000" }], READ, RUNNING), null);
});

test("a product whose number moved on after its last change says the number of the shelf, on that change only", () => {
  const items = [moved("20261218-1440", "LOW_STOCK", 2), moved("20261218-0750", "LOW_STOCK", 2)];
  const row = { skuId: "A", status: "IN_STOCK", units: 3 } as const;
  assert.equal(unitsSince(items[0], row, items), 3);
  assert.equal(unitsSince(items[1], row, items), null);
  assert.equal(unitsSince(items[0], { ...row, status: "LOW", units: 2 }, items), null);
  assert.equal(unitsSince(items[0], { ...row, status: "NOT_IN_VIEW" }, items), null);
  assert.equal(unitsSince(items[0], null, items), null);
});
