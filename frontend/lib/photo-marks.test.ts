// The marks on a camera photo (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { Box } from "./frame-geometry";
import { cornerPaths, outlinePaths, overlap, photoRegion, tagPlace } from "./photo-marks.ts";

test("both photos of a change are cut to the units, with room round them, inside the frame", () => {
  const r = photoRegion([[1187, 276, 78, 161], [905, 285, 62, 151]], 2560, 1440, 4 / 3);
  assert.ok(Math.abs(r.w / r.h - 4 / 3) < 1e-9);
  assert.ok(r.x < 905 && r.y < 276 && r.x + r.w > 1265 && r.y + r.h > 437);
  assert.deepEqual(photoRegion([], 2560, 1440, 4 / 3), { x: 0, y: 0, w: 2560, h: 1440 });
  const edge = photoRegion([[0, 0, 20, 40]], 2560, 1440, 4 / 3);
  assert.deepEqual([edge.x, edge.y], [0, 0]);
  const all = photoRegion([[0, 0, 2560, 1440]], 2560, 1440, 4 / 3);
  assert.deepEqual([all.w, all.h, all.y], [1920, 1440, 0]);
});

test("units apart are closed outlines", () => {
  assert.deepEqual(outlinePaths([[10, 10, 20, 40]], 0, 3), ["M10 10H30M30 10V50M10 50H30M10 10V50"]);
});

test("a unit in front hides the lines of the one behind it, and stays clear of them", () => {
  const [behind, front] = outlinePaths([[10, 0, 20, 40], [20, 10, 20, 50]], 0, 3);
  assert.equal(front, "M20 10H40M40 10V60M20 60H40M20 10V60");
  assert.equal(behind, "M10 0H30M30 0V7M10 40H17M10 0V40");
});

test("a unit wholly behind another one was counted, so it is drawn", () => {
  assert.equal(outlinePaths([[12, 12, 5, 5], [10, 10, 20, 40]], 0, 3)[0], "M12 12H17V17H12Z");
});

test("the empty place: units that touched are one place, others keep their own", () => {
  const { places, paths } = cornerPaths([[0, 0, 10, 20], [40, 0, 10, 20], [8, 5, 10, 20]], 0);
  assert.deepEqual(places, [[40, 0, 10, 20], [0, 0, 18, 25]]);
  assert.equal(paths.length, 2);
  assert.equal(paths[0].split("M").length - 1, 4); // never closed
  assert.deepEqual(cornerPaths([], 0), { paths: [], places: [] });
});

test("a place that is higher than the part shows more of the photo, up to its edge", () => {
  assert.deepEqual(overlap({ x: 100, y: 10, w: 160, h: 90 }, 160, 160, { w: 2560, h: 1440 }), { x: 100, y: 0, w: 160, h: 135 });
});

test("the tag stands on the highest unit, beside it where the picture ends", () => {
  const view = { x: 0, y: 0, w: 200, h: 100 };
  const units: Box[] = [[100, 50, 20, 40], [60, 30, 20, 40]];
  assert.deepEqual(tagPlace(units, view, 24, 24, 1), { x: 59, y: 5 });
  assert.deepEqual(tagPlace([[60, 10, 20, 40]], view, 24, 24, 1), { x: 35, y: 9 });
  assert.deepEqual(tagPlace([[2, 0, 20, 40]], view, 24, 24, 1), { x: 23, y: 0 });
});
