// The changes of the shelf in words (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { changeTime, isAlert, levels } from "./changes.ts";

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

test("the number before and after a change, or nothing when it is not told", () => {
  assert.deepEqual(levels({ level_before: 3, level_after: 2 }), { before: 3, after: 2 });
  assert.deepEqual(levels({ level_before: 0, level_after: 0 }), { before: 0, after: 0 });
  assert.equal(levels({ level_after: 2 }), null);
});
