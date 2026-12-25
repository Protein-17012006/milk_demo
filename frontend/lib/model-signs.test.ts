import assert from "node:assert/strict";
import { test } from "node:test";
import { signsOpen, signsTitle, signsView } from "./model-signs.ts";
import type { ApiSigns } from "./api-types.ts";

const signs = (over: Partial<ApiSigns> = {}): ApiSigns => ({
  day: "2026-12-18", today: false, until: "17:00",
  shelf_in_view: { value: [12, 13], usual: [11, 14] },
  units_per_photo: { value: 14, usual: [8, 17.25] },
  usual_from: "2026-12-10", usual_to: "2026-12-17", ...over,
});
const days = [{ units_by_hour: { "6": 1, "9": 2 } }, { units_by_hour: { "7": null } }];

test("the title says whether these are today's", () => {
  assert.equal(signsTitle(signs({ today: true })), "Signs that need no labels: today so far");
  assert.equal(signsTitle(signs()), "Signs that need no labels: nothing new since 18 Dec");
  assert.equal(signsTitle(null), "Signs that need no labels");
});

test("today beside the usual level of the same hours", () => {
  const view = signsView(signs(), days);
  assert.equal(view.now, "18 Dec");
  assert.equal(view.usual, "Usual, 10–17 Dec");
  assert.deepEqual(view.rows, [
    { label: "Shelf in view, 06:00 to 17:00", value: "12 of 13 checks", usual: "11–14 checks" },
    { label: "Units per photo", value: "14", usual: "8–17.3" },
  ]);
  assert.equal(signsView(signs({ today: true }), days).now, "Today so far");
});

test("an unknown level is said to be unknown, and one value is not a range", () => {
  const view = signsView(
    signs({ shelf_in_view: { value: [0, 0], usual: null }, units_per_photo: { value: null, usual: [5, 5] }, usual_from: null, usual_to: null }),
    []
  );
  assert.equal(view.usual, "Usual");
  assert.deepEqual(view.rows, [
    { label: "Shelf in view, up to 17:00", value: "not known", usual: "not known" },
    { label: "Units per photo", value: "not known", usual: "5" },
  ]);
});

test("the part stands open while the camera counts, or the shop has only just closed on a day with readings", () => {
  const display = { last_visible_at: "2026-12-17T21:55:00+07:00", close_time: "22:00" };
  assert.equal(signsOpen(true, { now: "2026-12-17T12:00:00+07:00", display }), true);
  assert.equal(signsOpen(false, { now: "2026-12-17T22:38:00+07:00", display }), true);
  assert.equal(signsOpen(false, { now: "2026-12-18T05:00:00+07:00", display }), false);
  assert.equal(signsOpen(false, { now: "2026-12-17T21:59:00+07:00", display }), false);
  assert.equal(signsOpen(false, { now: "2026-12-17T22:38:00+07:00", display: null }), false);
});
