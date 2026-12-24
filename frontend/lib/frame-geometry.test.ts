// Unit tests for the frame viewer's zoom region (run: npm test). Expected values are worked out by hand.
import { test } from "node:test";
import assert from "node:assert/strict";
import { closeUpRegion, focusRegion } from "./frame-geometry.ts";

const near = (a: number, b: number) => Math.abs(a - b) < 0.01;

test("one small box: min width 1/6 frame, 16:9, centred on the box", () => {
  // box centre (958 + 24, 277 + 6) = (982, 283); 1/6 of 2560×1440 is 426.67×240
  const r = focusRegion([[958, 277, 48, 12]], 2560, 1440);
  assert.ok(near(r.w, 2560 / 6) && near(r.h, 1440 / 6), JSON.stringify(r));
  assert.ok(near(r.x + r.w / 2, 982) && near(r.y + r.h / 2, 283), JSON.stringify(r));
});

test("margin is the largest box side on every side", () => {
  // tall box 20×300: margin 300 → 620×900, widened to 16:9 → 1600×900 around (1010, 650)
  const r = focusRegion([[1000, 500, 20, 300]], 2560, 1440);
  assert.ok(near(r.w, 1600) && near(r.h, 900), JSON.stringify(r));
  assert.ok(near(r.x, 210) && near(r.y, 200), JSON.stringify(r));
});

test("box at the top edge stays inside the frame", () => {
  const r = focusRegion([[464, 1, 57, 40]], 2560, 1440);
  assert.ok(r.y >= 0 && r.y + r.h <= 1440 && r.x >= 0 && r.x + r.w <= 2560, JSON.stringify(r));
  assert.ok(near(r.y, 0) && near(r.h, 240), JSON.stringify(r)); // shifted down, size kept
});

test("no boxes gives the full frame", () => {
  assert.deepEqual(focusRegion([], 2560, 1440), { x: 0, y: 0, w: 2560, h: 1440 });
});

test("boxes spread over the frame give the full frame", () => {
  assert.deepEqual(focusRegion([[0, 0, 100, 100], [2400, 1300, 150, 130]], 2560, 1440), { x: 0, y: 0, w: 2560, h: 1440 });
});

// --- The labeller's close-up of the highlighted box (spec 2026-11-28-blind-flavour-labels-design, 4.8) ---

test("a can: a fifth of its long side at the sides, a tenth above and below", () => {
  // the picture is wide and low, so the height decides how close a standing can looks: long side 140 -> 28 px at
  // each side, 14 px above and below
  assert.deepEqual(closeUpRegion([1000, 500, 70, 140], 2560, 1440), { x: 972, y: 486, w: 126, h: 168 });
});

test("a small TH pack: at least 80 px each way, around the box's centre (816, 143.5)", () => {
  assert.deepEqual(closeUpRegion([800, 130, 32, 27], 2560, 1440), { x: 776, y: 103.5, w: 80, h: 80 });
});

test("a box in the corner: the close-up is moved back inside the frame", () => {
  assert.deepEqual(closeUpRegion([2540, 1430, 20, 10], 2560, 1440), { x: 2480, y: 1360, w: 80, h: 80 });
});

test("a box taller than the frame once grown: that side is cut to the frame", () => {
  assert.deepEqual(closeUpRegion([0, 0, 100, 1400], 2560, 1440), { x: 0, y: 0, w: 660, h: 1440 });
});

test("a product's card looks closer than the shelf photo", () => {
  const cans: [number, number, number, number][] = [[1000, 600, 60, 130], [1060, 640, 60, 130]];
  const wide = focusRegion(cans, 2560, 1440);
  const close = focusRegion(cans, 2560, 1440, true);
  assert.ok(close.w < wide.w * 0.8, `${close.w} of ${wide.w}`);
  // every box stays whole inside the picture, with room around it
  for (const [x, y, w, h] of cans) {
    assert.ok(x > close.x && y > close.y && x + w < close.x + close.w && y + h < close.y + close.h);
  }
  assert.deepEqual(focusRegion([], 2560, 1440, true), { x: 0, y: 0, w: 2560, h: 1440 });
});
