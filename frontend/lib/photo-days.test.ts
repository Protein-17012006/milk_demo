// The words of "All changes" and of the window of photos (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { countedText, dayFrom, dayHeading, dayRange, noChangeOn, photosDiffer, photoTimes, wholeDay } from "./photo-days.ts";

test("the heading of a day, by the store's calendar", () => {
  const now = new Date("2026-12-18T00:30:00+07:00"); // still the 17th in Greenwich
  assert.deepEqual(["2026-12-18", "2026-12-17", "2026-12-16"].map((d) => dayHeading(d, now)), ["Today, 18 Dec", "Yesterday, 17 Dec", "16 Dec"]);
});

test("the days one can go to", () => {
  const now = new Date("2026-12-18T16:42:00+07:00");
  const items = [{ at: "20261218-1515" }, { at: "20261205-1350" }];
  assert.deepEqual([dayFrom("2026-12-31", 1), dayFrom("2026-12-01", -1)], ["2027-01-01", "2026-11-30"]);
  assert.deepEqual(dayRange(items, false, null, now), { first: "2026-12-05", last: "2026-12-18" });
  assert.deepEqual(dayRange(items, true, null, now), { first: null, last: "2026-12-18" }); // older ones can be read
  assert.deepEqual(dayRange(items, false, "2026-12-04", now), { first: "2026-12-04", last: "2026-12-18" });
  assert.deepEqual(dayRange([], false, null, now), { first: "2026-12-18", last: "2026-12-18" });
});

test("the oldest day read so far may lack some of its changes", () => {
  const items = [{ at: "20261218-1515" }, { at: "20261205-1350" }];
  assert.deepEqual(["2026-12-06", "2026-12-05", "2026-12-04"].map((d) => wholeDay(d, items, true)), [true, false, false]);
  assert.equal(wholeDay("2026-12-05", items, false), true);
  assert.equal(wholeDay("2026-12-18", [], true), false);
});

test("a day without a change says what is known, and no more", () => {
  const now = new Date("2026-12-18T16:42:00+07:00");
  assert.equal(noChangeOn("2026-12-17", false, "all", now), "The shelf was not measured on 17 Dec.");
  assert.equal(noChangeOn("2026-12-17", true, "all", now), "No change on 17 Dec.");
  assert.equal(noChangeOn("2026-12-18", true, "alerts", now), "No alert on 18 Dec so far.");
  assert.equal(noChangeOn("2026-12-17", undefined, "all", now), "No change was read on 17 Dec.");
  assert.equal(noChangeOn("2026-12-17", undefined, "restocked", now), "No restock was read on 17 Dec.");
  assert.equal(noChangeOn("2026-12-17", true, "restocked", now), "No restock on 17 Dec.");
});

test("when the two photos were taken, as far as the API tells", () => {
  const now = new Date("2026-12-18T16:42:00+07:00");
  assert.deepEqual(photoTimes({ at: "20261218-1515" }, now), { before: "Before 15:15", after: "After 15:15" });
  assert.deepEqual(photoTimes({ at: "20261218-0635", after_gap: true, gap_from: "20261217-2050" }, now), { before: "Before 20:55, 17 Dec", after: "After 06:35" });
});

test("the number the page counted, and why a photo can show another", () => {
  const box = [0, 0, 1, 1] as [number, number, number, number];
  const e = { level_before: 3, level_after: 2 };
  const same = { before_url: "b", after_url: "a", before_boxes: [box, box, box], after_boxes: [box, box] };
  assert.equal(countedText(e, same), "The camera counted 3, then 2.");
  assert.equal(countedText(e, { ...same, before_boxes: [box, box] }), "The camera counted 3, then 2. A count comes from three photos, so one photo can show more or fewer.");
  assert.equal(countedText(e, undefined), "The camera counted 3, then 2.");
  assert.equal(countedText({}, same), null);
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
