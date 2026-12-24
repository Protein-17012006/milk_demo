// The two day columns of the shelf (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiShelfEvent } from "./api-types";
import { dayCell, dayWords, shelfDays } from "./shelf-days.ts";

const RUNNING = new Date("2026-12-18T16:43:00+07:00");
const READ = "2026-12-18T16:40:29+07:00";
const ev = (type: ApiShelfEvent["type"], at = "20261218-1515") => ({ type, at });
const times = (type: ApiShelfEvent["type"], n: number) => Array.from({ length: n }, () => ev(type));

test("one change says its hour, several say how often", () => {
  assert.equal(dayWords([ev("LOW_STOCK")]), "Low 15:15");
  assert.equal(dayWords([ev("OOS", "20261218-0635")]), "Out of stock 06:35");
  assert.equal(dayWords(times("LOW_STOCK", 2)), "Low twice");
  assert.equal(dayWords(times("LOW_STOCK", 4)), "Low 4 times");
  assert.equal(dayWords([]), "");
});

test("two kinds stand worst first, whatever came last", () => {
  assert.equal(dayWords([ev("RESTOCKED"), ev("LOW_STOCK")]), "Low, restocked");
  assert.equal(dayWords([...times("RESTOCKED", 2), ...times("LOW_STOCK", 3)]), "Low 3 times, restocked twice");
  assert.equal(dayWords([...times("RESTOCKED", 3), ev("DEPLETED")]), "Count fell, restocked 3 times");
  assert.equal(dayWords([ev("LOW_STOCK"), ev("OOS")]), "Out of stock, low");
});

test("of three kinds the worst and the newest are named: who has just filled the shelf looks for it", () => {
  assert.equal(dayWords([ev("RESTOCKED"), ...times("LOW_STOCK", 2), ev("OOS")]), "Out of stock, restocked, and more");
  assert.equal(dayWords([...times("LOW_STOCK", 2), ev("RESTOCKED"), ev("OOS")]), "Out of stock, low twice, and more");
  assert.equal(dayWords([ev("OOS"), ev("LOW_STOCK"), ev("RESTOCKED")]), "Out of stock, low, and more");
});

test("a day that is not read to its end says so in its counts", () => {
  assert.equal(dayWords(times("LOW_STOCK", 4), true), "Low at least 4 times");
  assert.equal(dayWords(times("LOW_STOCK", 2), true), "Low at least twice");
});

test("a product the camera saw again was counted 0, not out of stock", () => {
  const again = { outAt: "2026-12-18T06:35:00+07:00", seenAt: "2026-12-18T16:35:28+07:00", lately: true };
  const out = ev("OOS", "20261218-0635");
  assert.equal(dayWords([out], false, again), "Counted 0 at 06:35");
  assert.equal(dayWords([ev("LOW_STOCK"), out], false, again), "Counted 0, low");
});

const measured = (...days: string[]) => (key: string) => days.includes(key);

test("the day of the last reading and the calendar day before it", () => {
  assert.deepEqual(shelfDays(READ, RUNNING, measured("2026-12-17"), null), [
    { key: "2026-12-18", heading: "Today, 18 Dec", measured: true, partly: false },
    { key: "2026-12-17", heading: "Yesterday, 17 Dec", measured: true, partly: false },
  ]);
  // six days later: the same two days by their dates, nothing is called today
  assert.deepEqual(shelfDays(READ, new Date("2026-12-24T21:40:00+07:00"), measured("2026-12-17"), null).map((d) => d.heading), ["18 Dec", "17 Dec"]);
});

test("the camera is back after six days: the day before was not measured", () => {
  const days = shelfDays("2026-12-24T21:41:00+07:00", new Date("2026-12-24T21:43:00+07:00"), measured("2026-12-18"), null);
  assert.deepEqual(days.map((d) => [d.heading, d.measured]), [["Today, 24 Dec", true], ["Yesterday, 23 Dec", false]]);
});

test("without a reading in the last 14 days there are no columns, and none for a day before them", () => {
  assert.deepEqual(shelfDays(READ, new Date("2027-01-02T09:00:00+07:00"), measured(), null), []);
  assert.deepEqual(shelfDays(null, RUNNING, measured(), null), []);
  assert.deepEqual(shelfDays(READ, new Date("2026-12-31T09:00:00+07:00"), measured(), null).map((d) => d.key), ["2026-12-18"]);
});

test("a day the changes were not read back to is known to be cut", () => {
  assert.deepEqual(shelfDays(READ, RUNNING, measured("2026-12-17"), "2026-12-17").map((d) => d.partly), [false, true]);
  assert.deepEqual(shelfDays(READ, RUNNING, measured("2026-12-17"), "2026-12-18").map((d) => d.partly), [true, true]);
});

const day = (over = {}) => ({ key: "2026-12-17", heading: "Yesterday, 17 Dec", measured: true as boolean | undefined, partly: false, ...over });

test("no change is said only of a day that was measured and read", () => {
  assert.deepEqual(dayCell([], day()), { words: "No change", quiet: true });
  assert.equal(dayCell([], day({ measured: false })), null); // the heading says it
  assert.equal(dayCell([], day({ partly: true })), null);
  assert.deepEqual(dayCell([], day({ measured: undefined })), { words: "No change read", quiet: true }); // nobody could say whether it was measured
  assert.deepEqual(dayCell([ev("LOW_STOCK")], day()), { words: "Low 15:15", quiet: false });
});

test("a product whose place was not in view that day did not stand still, nobody saw it", () => {
  assert.deepEqual(dayCell([], day(), "2026-12-16T12:15:00+07:00"), { words: "Not in view", quiet: true });
  assert.deepEqual(dayCell([], day(), "2026-12-18T12:15:00+07:00"), { words: "No change", quiet: true });
});
