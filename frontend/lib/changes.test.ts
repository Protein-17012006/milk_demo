// The changes of the shelf in words (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { accuracyText, changeTime, confirmText, isAlert, levels } from "./changes.ts";

test("the time of a change, with the date on another day", () => {
  const now = new Date("2026-12-23T10:00:00+07:00");
  assert.equal(changeTime({ at: "20261218-1415" }, now), "14:15, 18 Dec");
  assert.equal(changeTime({ at: "20261223-0915" }, now), "09:15");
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
