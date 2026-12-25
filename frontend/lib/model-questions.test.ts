import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiCheckView, ApiQuestion } from "./api-types";
import { boxSpots, captionText, lineDays, lineTop, questionText, shelfInSight } from "./model-questions.ts";

const view = (over: Partial<ApiCheckView> = {}): ApiCheckView => ({
  taken_at: "2026-12-09T06:50:00+07:00", url: null, units: 2, boxes: [[10, 20, 30, 40], [100, 200, 10, 10]], ...over,
});
const none = { before: null, now: null };
const NAMES = { choc: "Slide Choc 145g" };

test("the three rules, each a sentence from its own numbers", () => {
  const fell: ApiQuestion = { rule: "fell_by_half", at: "06:55", from: 13, to: 2, ...none };
  assert.deepEqual(questionText(fell, NAMES, true), {
    lead: null,
    rest: "Units per photo fell from 13 to 2 at 06:55 and have stayed there. The shelf is still in the photo.",
  });
  const gone: ApiQuestion = { rule: "product_gone", sku: "choc", today: [4, 52], yesterday: [125, 151], ...none };
  assert.deepEqual(questionText(gone, NAMES, true), {
    lead: "Slide Choc 145g",
    rest: " was there in 125 of 151 checks yesterday, and in 4 of 52 today.",
  });
  const empty: ApiQuestion = { rule: "nothing_on_the_shelf", at: "14:05", ...none };
  assert.deepEqual(questionText(empty, NAMES, true), {
    lead: null,
    rest: "No unit has been counted since 14:05. The shelf is still in the photo.",
  });
});

test("the words under a photo: its time and the number of frames on it", () => {
  assert.equal(captionText(view(), "2026-12-09T12:02:00+07:00"), "06:50, 2 units");
  assert.equal(captionText(view({ units: 1 }), "2026-12-09T12:02:00+07:00"), "06:50, 1 unit");
  assert.equal(captionText(view({ taken_at: "2026-12-08T11:55:00+07:00", units: 8 }), "2026-12-09T12:02:00+07:00"), "11:55, 8 Dec, 8 units");
});

test("both photos are cut around the frames of both", () => {
  assert.deepEqual(boxSpots([view({ boxes: [[10, 20, 30, 40]] }), null, view({ boxes: [[5, 5, 1, 1]] })]), [
    { x: 10, y: 20 }, { x: 40, y: 60 }, { x: 5, y: 5 }, { x: 6, y: 6 },
  ]);
  assert.deepEqual(boxSpots([null, null]), []);
});

test("the lines are yesterday's and today's readings on one day of opening hours", () => {
  const readings: Record<string, [string, number | null][]> = {
    "2026-12-09": [["05:55", 9], ["06:00", 12], ["06:05", null], ["06:10", 2]],
    "2026-12-08": [["06:00", 6], ["21:55", 1], ["22:00", 9]],
  };
  const days = lineDays(readings, "2026-12-09T12:02:00+07:00", "06:00", "22:00");
  assert.deepEqual(days.map((d) => d.title), ["Yesterday, 8 Dec", "Today, 9 Dec"]);
  assert.equal(days[1].points.length, 192);
  assert.deepEqual(days[1].points.slice(0, 3), [{ at: "06:00", value: 12 }, { at: "06:05", value: null }, { at: "06:10", value: 2 }]);
  assert.deepEqual(days[0].points[191], { at: "21:55", value: 1 });
  assert.equal(lineTop(days), 15); // 12 and a fifth more, rounded up
  assert.deepEqual(lineDays(null, "2026-12-09T12:02:00+07:00", null, null), []);
});

test("an older day is named by its date; no readings leave a low scale", () => {
  const days = lineDays({ "2026-12-06": [["07:00", null]] }, "2026-12-09T12:02:00+07:00", null, null);
  assert.equal(days[0].title, "6 Dec");
  assert.equal(lineTop(days), 5);
});

test("the shelf is said to be in the photo only while the latest reading sees it", () => {
  const fell = { rule: "fell_by_half", from: 17, to: 7, at: "09:40", before: null, now: null } as never;
  const gone = { rule: "nothing_on_the_shelf", at: "09:40", before: null, now: null } as never;
  assert.ok(questionText(fell, NAMES, true).rest.endsWith("have stayed there. The shelf is still in the photo."));
  assert.ok(questionText(fell, NAMES, false).rest.endsWith("have stayed there."));
  assert.equal(questionText(gone, NAMES, false).rest, "No unit has been counted since 09:40.");
  const page = (visible: boolean, at = "2026-12-18T09:55:00+07:00") => ({
    display: { store_id: "s", open_time: "06:00", close_time: "22:00", visible, last_visible_at: at, updated_at: at }, score: null, days: [],
  }) as never;
  const now = new Date("2026-12-18T10:00:00+07:00");
  assert.equal(shelfInSight(page(true), now), true);
  assert.equal(shelfInSight(page(false), now), false);
  assert.equal(shelfInSight(page(true, "2026-12-18T08:00:00+07:00"), now), false);
  assert.equal(shelfInSight(page(true), new Date("2026-12-18T23:00:00+07:00")), false);
});
