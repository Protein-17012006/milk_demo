// The words of "All changes" and of the window of photos (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { dayCount, dayHeading, photosDiffer, timesText } from "./photo-days.ts";

test("the heading of a day, by the store's calendar", () => {
  const now = new Date("2026-12-18T00:30:00+07:00"); // still the 17th in Greenwich
  assert.deepEqual(["2026-12-18", "2026-12-17", "2026-12-16"].map((d) => dayHeading(d, now)), ["Today, 18 Dec", "Yesterday, 17 Dec", "16 Dec"]);
});

test("how many times a change came that day, and not more than is known", () => {
  const earlier = [{ at: "20261217-1500" }, { at: "20261217-0750" }];
  assert.equal(timesText({ earlier }, false), "3 times from 07:50");
  assert.equal(timesText({ earlier }, true), "at least 3 times");
  assert.equal(timesText({ earlier: [] }, false), null);
});

test("a day that is not wholly loaded says so", () => {
  assert.equal(dayCount(23, "change", false), "23 changes");
  assert.equal(dayCount(1, "alert", false), "1 alert");
  assert.equal(dayCount(5, "change", true), "5 changes so far · Load more for the rest");
});

test("a photo can show another number than the change", () => {
  const box = [0, 0, 1, 1] as [number, number, number, number];
  const e = { level_before: 3, level_after: 2 };
  const p = { before_url: "b", after_url: "a", before_boxes: [box, box], after_boxes: [box, box] };
  assert.equal(photosDiffer(e, p), true); // Slide Original, 18 Dec 15:15: "3 → 2", two outlined in the photo before
  assert.equal(photosDiffer(e, { ...p, before_boxes: [box, box, box] }), false);
  assert.equal(photosDiffer(e, { ...p, before_url: null }), false); // no photo, nothing to explain
  assert.equal(photosDiffer(e, { before_url: "b", after_url: "a" }), false); // an older change has no boxes
  assert.equal(photosDiffer(e, undefined), false);
});
