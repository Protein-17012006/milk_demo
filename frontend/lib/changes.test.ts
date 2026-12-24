// The changes of the shelf in words (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiShelfEvent } from "./api-types";
import { accuracyText, changesByDay, changeText, changeTime, confirmText, earlierText, foldEvents, gapText, isAlert, levels } from "./changes.ts";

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
