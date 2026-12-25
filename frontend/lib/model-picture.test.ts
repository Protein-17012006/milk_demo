import { test } from "node:test";
import assert from "node:assert/strict";
import {
  barLabel, barParts, checkPoints, cropRegion, hourPoints, legendCounts, linePaths, endLabels, lineSummary, markText, nearestMark,
  pointText, stepPoint,
} from "./model-picture.ts";

test("a bar leaves out what is none, and says its three numbers", () => {
  assert.deepEqual(barParts(80, 17, 0), [{ kind: "right", value: 80 }, { kind: "missed", value: 17 }]);
  assert.equal(barLabel("Of 100 units", 80, 17, 3), "Of 100 units: 80 right, 17 missed, 3 called something else");
});

test("the line has the hours 6 to 21 and breaks where the shelf is not in the photo", () => {
  const points = hourPoints({ "6": 12, "7": 13, "8": null, "9": 30, "21": 0, "22": 5 });
  assert.equal(points.length, 16);
  assert.deepEqual(points[0], { at: "6:00", value: 12 });
  assert.equal(points[2].value, null);
  assert.equal(points[4].value, null); // an hour that was not sent is unknown, not 0
  const { line, area } = linePaths(points);
  // two points side by side, one alone, one alone: three pieces, the fixed scale 0 to 25, a slot wide each
  assert.equal(line.length, 3);
  assert.equal(line[0], "M0 52 L3.13 52 L9.38 48 L12.5 48");
  assert.equal(line[1], "M18.75 0 L21.88 0 L25 0");
  assert.equal(line[2], "M93.75 100 L96.88 100 L100 100");
  assert.equal(area[0], "M0 100 L0 52 L3.13 52 L9.38 48 L12.5 48 L12.5 100 Z");
});

test("the line says its ends, and arrows walk the known points", () => {
  const points = hourPoints({ "6": 12, "7": null, "16": 13 });
  assert.equal(lineSummary("Units per photo, 18 Dec", points), "Units per photo, 18 Dec: from 12 at 6:00 to 13 at 16:00. Arrow keys read each hour.");
  // a line of single readings, minutes apart, does not say "hour"
  assert.match(lineSummary("Units per photo, 18 Dec", points, "reading"), /Arrow keys read each reading\.$/);
  assert.equal(lineSummary("Units per photo, 18 Dec", hourPoints({})), "Units per photo, 18 Dec: not known for any hour.");
  assert.equal(pointText({ at: "6:00", value: 1 }), "1 unit per photo");
  assert.equal(pointText({ at: "7:00", value: null }), "shelf not in the photo");
  // an hour nothing was sent for is not said to be a hidden shelf
  assert.equal(pointText(hourPoints({ "6": 1 })[1]), "no reading");
  assert.equal(stepPoint(null, 1, 16), 0);
  assert.equal(stepPoint(null, -1, 16), 15);
  assert.equal(stepPoint(15, 1, 16), 15);
  assert.equal(stepPoint(3, -1, 16), 2);
});

test("readings of every check make their own points", () => {
  assert.deepEqual(checkPoints([["06:00", 13], ["06:05", null]]), [{ at: "06:00", value: 13 }, { at: "06:05", value: null }]);
});

const frame = { w: 2000, h: 1000 };

test("a photo is cut around its places and kept inside the frame", () => {
  assert.deepEqual(cropRegion(undefined, frame), { x: 0, y: 0, w: 2000, h: 1000 });
  assert.deepEqual(cropRegion([], frame), { x: 0, y: 0, w: 2000, h: 1000 });
  assert.deepEqual(cropRegion([{ x: 1000, y: 500 }], frame, { size: 200, ratio: 1 }), { x: 900, y: 400, w: 200, h: 200 });
  assert.deepEqual(cropRegion([{ x: 10, y: 990 }], frame, { size: 200, ratio: 2 }), { x: 0, y: 900, w: 200, h: 100 });
  // two places far apart: the part holds both with a margin of an eighth of the size on each side
  assert.deepEqual(cropRegion([{ x: 600, y: 500 }, { x: 1400, y: 500 }], frame, { size: 200, ratio: 1 }), { x: 575, y: 75, w: 850, h: 850 });
});

test("a mark says what happened to its unit", () => {
  const names = { a: "Slide Cheese 145g", b: "Slide Barbecue 150g" };
  assert.equal(markText({ x: 0, y: 0, result: "right", sku: "a", said: "a" }, names), "Right: Slide Cheese 145g");
  assert.equal(markText({ x: 0, y: 0, result: "missed", sku: "a", said: null }, names), "Missed: Slide Cheese 145g");
  assert.equal(markText({ x: 0, y: 0, result: "wrong_name", sku: "a", said: "b" }, names), "Called something else: Slide Cheese 145g, called Slide Barbecue 150g");
  assert.equal(markText({ x: 0, y: 0, result: "hidden", sku: null, said: null }, names), "Too hidden to name");
  assert.equal(markText({ x: 0, y: 0, result: "not_judged", sku: null, said: null }, names), "Not judged");
});

test("the legend counts the marks of the photo and those the crop leaves out", () => {
  const marks = [
    { x: 10, y: 10, result: "right" as const },
    { x: 50, y: 50, result: "missed" as const },
    { x: 900, y: 900, result: "missed" as const },
  ];
  assert.deepEqual(legendCounts(marks, { x: 0, y: 0, w: 100, h: 100 }), { right: 1, missed: 2, wrong_name: 0, hidden: 0, not_judged: 0, outside: 1 });
});

test("a press picks the nearest mark in reach", () => {
  const spots = [{ x: 10, y: 10 }, { x: 40, y: 10 }];
  assert.equal(nearestMark(spots, { x: 30, y: 10 }, 44), 1);
  assert.equal(nearestMark(spots, { x: 200, y: 10 }, 44), null);
});

test("the two ends of a line carry their number at their own point", () => {
  const points = [{ at: "06:00", value: null }, { at: "07:00", value: 8 }, { at: "08:00", value: 4 }, { at: "09:00", value: null }];
  assert.deepEqual(endLabels(points, 10), [
    { x: 37.5, y: 80, text: "8" },
    { x: 62.5, y: 40, text: "4" },
  ]);
  assert.deepEqual(endLabels([{ at: "06:00", value: 5 }], 10), [{ x: 50, y: 50, text: "5" }]);
  assert.deepEqual(endLabels([{ at: "06:00", value: null }], 10), []);
});

test("a step of a question's line without a reading is not said to be a hidden shelf", () => {
  const [day] = lineDays({ "2026-12-18": [["06:00", null]] }, "2026-12-18T07:00:00+07:00", "06:00", "07:00");
  assert.equal(pointText(day.points[0]), "shelf not in the photo");
  assert.equal(pointText(day.points[1]), "no reading");
});

import { lineDays } from "./model-questions.ts";
