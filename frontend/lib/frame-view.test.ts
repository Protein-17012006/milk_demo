// Unit tests for the labelling page's picture view (run: npm test). Expected values are worked out by hand.
import { test } from "node:test";
import assert from "node:assert/strict";
import { dayView, freeSide, markSize, pan, reveal, zoomAt } from "./frame-view.ts";
import type { Box } from "./frame-geometry.ts";

const near = (a: number, b: number, eps = 1e-6) => Math.abs(a - b) < eps;

// 40 boxes of 50x50 on a grid inside 800..1500 x 150..800 (8 columns x 5 rows)
function grid(): Box[] {
  const boxes: Box[] = [];
  for (let r = 0; r < 5; r++) for (let c = 0; c < 8; c++) boxes.push([800 + c * 90, 150 + r * 130, 50, 50]);
  return boxes;
}

test("a stray box does not widen the day view", () => {
  // lefts sorted: 40 values 800..1430 then 2300; p3 index round(0.03*40)=1 -> 800 (the grid's 2nd value is 800 as
  // column 0 repeats 5 times). rights p97 index round(0.97*40)=39 -> 1480 (grid max 1430+50), not the stray 2350.
  const boxes = [...grid(), [2300, 1300, 50, 50] as Box];
  // box 800..1480 x 150..720 = 680 x 570, x1.45 = 986 x 826.5, centre (1140, 435); aspect 1.2 widens nothing
  // (986 / 826.5 = 1.19 < 1.2 so the width is widened to 826.5 * 1.2 = 991.8): x from 644.1 to 1635.9
  const v = dayView(boxes, 2560, 1440, 1.2);
  assert.ok(v.x >= 0 && v.x + v.w <= 1800, JSON.stringify(v));
  assert.ok(near(v.w, 991.8) && near(v.h, 826.5) && near(v.x, 644.1), JSON.stringify(v));
});

test("the view has the asked aspect", () => {
  for (const aspect of [1208 / 814, 16 / 9, 1]) {
    const v = dayView(grid(), 2560, 1440, aspect);
    assert.ok(near(v.w / v.h, aspect), JSON.stringify(v));
  }
});

test("day view numbers: percentiles, 1.45 about the centre, widened to the aspect", () => {
  // one row of 4 boxes 100x100 at x = 100, 300, 500, 700, y = 200: n=4, p3 index round(0.09)=0, p97 index round(2.91)=3
  // lefts 100, rights 800, tops 200, bottoms 300 -> box 700 x 100 centred (450, 250); x1.45 -> 1015 x 145
  // aspect 2: height widened to 1015/2 = 507.5, centred on y 250
  const boxes: Box[] = [[100, 200, 100, 100], [300, 200, 100, 100], [500, 200, 100, 100], [700, 200, 100, 100]];
  const v = dayView(boxes, 2560, 1440, 2);
  assert.ok(near(v.w, 1015) && near(v.h, 507.5), JSON.stringify(v));
  assert.ok(near(v.x, 450 - 507.5) && near(v.y, 250 - 253.75), JSON.stringify(v));
});

test("no boxes gives the whole frame", () => {
  assert.deepEqual(dayView([], 2560, 1440, 2560 / 1440), { x: 0, y: 0, w: 2560, h: 1440 });
  // aspect 2 is wider than 16:9: the height 1440 stays, width 2880 about the centre 1280
  const v = dayView([], 2560, 1440, 2);
  assert.ok(near(v.w, 2880) && near(v.h, 1440) && near(v.x, -160) && near(v.y, 0), JSON.stringify(v));
  // aspect 1: width 2560 stays, height 2560 about the centre 720
  const s = dayView([], 2560, 1440, 1);
  assert.ok(near(s.w, 2560) && near(s.h, 2560) && near(s.x, 0) && near(s.y, -560), JSON.stringify(s));
});

test("zooming keeps the cursor's point", () => {
  const view = { x: 800, y: 200, w: 1000, h: 500 };
  const base = view;
  const px = 1100, py = 300;
  const fx = (px - view.x) / view.w, fy = (py - view.y) / view.h; // 0.3, 0.2
  const z = zoomAt(view, px, py, 0.5, base);
  assert.ok(near(z.w, 500) && near(z.h, 250), JSON.stringify(z));
  assert.ok(near((px - z.x) / z.w, fx) && near((py - z.y) / z.h, fy), JSON.stringify(z));
  assert.ok(near(z.x, 950) && near(z.y, 250), JSON.stringify(z)); // 1100 - 0.3*500, 300 - 0.2*250
  assert.deepEqual(view, { x: 800, y: 200, w: 1000, h: 500 }); // argument untouched
});

test("zoom stops at 140 px and at 2.5 times the day view", () => {
  const base = { x: 0, y: 0, w: 1000, h: 500 };
  const inn = zoomAt({ x: 0, y: 0, w: 150, h: 75 }, 30, 15, 0.1, base);
  assert.ok(near(inn.w, 140) && near(inn.h, 70), JSON.stringify(inn));
  assert.ok(near((30 - inn.x) / inn.w, 0.2) && near((15 - inn.y) / inn.h, 0.2), JSON.stringify(inn));
  const out = zoomAt({ x: 0, y: 0, w: 2000, h: 1000 }, 1000, 250, 3, base);
  assert.ok(near(out.w, 2500) && near(out.h, 1250), JSON.stringify(out));
  assert.ok(near((1000 - out.x) / out.w, 0.5) && near((250 - out.y) / out.h, 0.25), JSON.stringify(out));
});

test("pan moves the view and changes nothing else", () => {
  assert.deepEqual(pan({ x: 10, y: 20, w: 300, h: 200 }, -5, 7), { x: 5, y: 27, w: 300, h: 200 });
});

test("reveal moves only when the box is outside", () => {
  const view = { x: 100, y: 100, w: 400, h: 300 };
  assert.equal(reveal(view, [150, 150, 50, 50]), view); // inside: same object
  assert.equal(reveal(view, [100, 100, 400, 300]), view); // touching the edges counts as inside
  const r = reveal(view, [1000, 900, 40, 20]); // centre (1020, 910)
  assert.ok(near(r.w, 400) && near(r.h, 300) && near(r.x, 820) && near(r.y, 760), JSON.stringify(r));
  const half = reveal(view, [480, 150, 50, 50]); // sticks out to the right: centre (505, 175)
  assert.ok(near(half.x, 305) && near(half.y, 25), JSON.stringify(half));
});

test("a box's number is never smaller than 11 screen pixels", () => {
  const view = { x: 0, y: 0, w: 1240, h: 620 };
  // one screen pixel per frame pixel: a 62nd of the view (20 px) is large enough
  assert.equal(markSize(view, { w: 1240, h: 620 }), 20);
  // drawn at a quarter: a 62nd of the view would be 5 px, so 11 px = 44 frame pixels
  assert.ok(near(markSize(view, { w: 310, h: 155 }), 44));
  // the picture is fitted inside the area: the tighter side gives the scale
  assert.ok(near(markSize(view, { w: 310, h: 600 }), 44));
  assert.equal(markSize(view, null), 20); // not measured yet
});

test("the free side of a box, for a panel that must not cover it", () => {
  const view = { x: 100, y: 0, w: 1000, h: 500 };
  assert.deepEqual(freeSide(view, [800, 100, 100, 200]), { side: "left", room: 0.7 });
  assert.deepEqual(freeSide(view, [200, 100, 100, 200]), { side: "right", room: 0.8 });
  assert.deepEqual(freeSide(view, null), { side: "right", room: 1 });
  assert.equal(freeSide(view, [0, 0, 2000, 100]).room, 0); // wider than the view: no room on either side
});
