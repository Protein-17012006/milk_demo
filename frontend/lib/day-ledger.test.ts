// Unit tests for the day book of a figure (run: npm test).
import { test } from "node:test";
import assert from "node:assert/strict";
import { dayLedger, dayStep, roundTop } from "./day-ledger.ts";

const rows = (...values: (number | null)[]) => values.map((value, i) => ({ label: `${i + 1} Dec`, value }));

test("a day nobody measured has no point and breaks the line; it is never 0", () => {
  const l = dayLedger(rows(80, 60, null, 90, 100), "%");
  assert.equal(l.points[2].y, null);
  assert.deepEqual(l.lines.map((run) => run.map((p) => p.value)), [[80, 60], [90, 100]]);
  assert.deepEqual(l.gaps.map((g) => [g.from, g.to]), [[2, 2]]);
});

test("a measured 0 stands on the line", () => {
  const l = dayLedger(rows(0, 4, null));
  assert.equal(l.points[0].y, 0);
  assert.equal(l.lines.length, 1);
});

test("a day measured between two that were not is a point without a line", () => {
  const l = dayLedger(rows(null, 5, null));
  assert.equal(l.lines.length, 0);
  assert.equal(l.points[1].y, 1);
  assert.equal(l.gaps.length, 2);
});

test("a share runs from 0 to 100 whatever its values; a count to a round number", () => {
  assert.equal(dayLedger(rows(60, 80), "%").top, 100);
  assert.equal(dayLedger(rows(7, 24)).top, 25);
  assert.equal(roundTop(2), 2);
  assert.equal(roundTop(7), 8);
  assert.equal(roundTop(16.1), 20);
  assert.equal(roundTop(143), 150);
  assert.equal(roundTop(0), 1);
});

test("days stand in the middle of their own columns and a gap covers its columns", () => {
  const l = dayLedger(rows(1, 1, null, null));
  assert.deepEqual(l.points.map((p) => p.x), [0.125, 0.375, 0.625, 0.875]);
  assert.deepEqual([l.gaps[0].x0, l.gaps[0].x1], [0.5, 1]);
});

test("the lowest and the last say their value, never two side by side", () => {
  assert.deepEqual(dayLedger(rows(81, 78, 66, 80, 80, 80, 96, 80, null, null, null, null, null, null), "%").told, [2, 7]);
  assert.deepEqual(dayLedger(rows(80, 80, 80, 80, 80, 20, 80), "%").told, [5, 6]);
  assert.deepEqual(dayLedger(rows(90, 80, 80, 20, 80, 80, 80), "%").told, [3, 6]);
  assert.deepEqual(dayLedger(rows(null, null)).told, []);
});

test("nothing at all is an empty book, not an error", () => {
  assert.deepEqual(dayLedger([]), { points: [], top: 1, lines: [], gaps: [], told: [] });
});

test("two weeks write every day, today every third hour, 90 days one in two weeks", () => {
  assert.equal(dayStep(14), 1);
  assert.equal(dayStep(24), 3);
  assert.equal(dayStep(90), 14);
});

test("a point the line comes down to has its number under it, unless it stands near the foot", () => {
  assert.deepEqual(dayLedger(rows(81, 66, 80, 80, 96, null), "%").points.map((p) => p.below), [false, true, false, true, false, false]);
  assert.equal(dayLedger(rows(80, 80, 85), "%").points[1].below, false); // the line hardly moves
  assert.equal(dayLedger(rows(80, 5, 80), "%").points[1].below, false);
});
