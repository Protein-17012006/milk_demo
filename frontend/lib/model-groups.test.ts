import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiLostGroup } from "./api-types";
import { captionText, dayColumns, groupBig, groupText, groupTitle, seeText } from "./model-groups.ts";

const group = (over: Partial<ApiLostGroup> = {}): ApiLostGroup => ({
  key: "back",
  sku: null,
  lost: 30,
  per_100: 6.4,
  of: 200,
  places: 12,
  photos: 25,
  by_day: { "2026-12-11": [45, 100], "2026-12-10": [0, 20], "2026-12-12": [0, 0] },
  too_hidden_here: 0,
  picture: { photo: "p", x: 1, y: 2, lost_in: 9, there_in: 11, taken_at: "2026-12-18T12:40:26+07:00", url: null },
  ...over,
});
const allDay = group({
  key: "all_day:th",
  sku: "th",
  lost: 36,
  of: 80,
  places: 4,
  photos: 9,
  zero_days: ["2026-12-18"],
  by_day: { "2026-12-16": [0, 0], "2026-12-17": [0, 44], "2026-12-18": [36, 36] },
});
const NAMES = { th: "TH true MILK Sữa Tươi 180ml", th2: "TH true MILK Sữa Tươi Ít Đường 180ml" };

test("the name of each group, the product and its day from the data", () => {
  assert.equal(groupTitle(group(), NAMES), "Back row");
  assert.equal(groupTitle(group({ key: "lower" }), NAMES), "Lower shelf");
  assert.equal(groupTitle(group({ key: "front" }), NAMES), "Front row");
  assert.equal(groupTitle(group({ key: "something_else" }), NAMES), "Called something else");
  assert.equal(groupTitle(allDay, NAMES, ["th"]), "TH true MILK, 18 Dec");
  assert.equal(groupTitle(allDay, NAMES, ["th", "th2"]), "TH true MILK Sữa Tươi 180ml, 18 Dec");
  assert.equal(groupTitle({ ...allDay, zero_days: ["2026-12-16", "2026-12-18"] }, NAMES), "TH true MILK, 2 days");
});

test("the big number is never 0 for a group that lost something", () => {
  assert.equal(groupBig(group()), "6");
  assert.equal(groupBig(group({ per_100: 0.4 })), "<1");
});

test("a zone's sentence has the denominator and the places", () => {
  assert.deepEqual(groupText(group()), { long: "30 of 200 units missed, at 12 places.", short: "30 of 200 units missed" });
  assert.equal(groupText(group({ places: 1 })).long, "30 of 200 units missed, at 1 place.");
});

test("called something else by the time of day, from by_time", () => {
  const swapped = group({ key: "something_else", lost: 30, of: 1200, places: 11, by_time: { before_17: [28, 900], from_17: [2, 300] } });
  assert.deepEqual(groupText(swapped), {
    long: "30 of 1,200 units, at 11 places. 28 of 900 before 17:00, 2 of 300 after.",
    short: "30 of 1,200 called something else",
  });
  assert.equal(groupText({ ...swapped, by_time: { before_17: [30, 1200], from_17: [0, 0] } }).long, "30 of 1,200 units, at 11 places.");
});

test("a product not counted all day: what was seen that day and the day before", () => {
  assert.deepEqual(groupText(allDay), { long: "0 of 36 seen in 9 photos. The day before, 44 of 44.", short: "36 of 36 units missed" });
  // the product was lost on other days too: the photos of the group are not those of the day
  assert.equal(groupText({ ...allDay, lost: 40 }).long, "0 of 36 seen on 18 Dec. The day before, 44 of 44.");
  // the day before with the product is not yesterday
  const gap = { ...allDay, by_day: { "2026-12-15": [4, 44], "2026-12-18": [36, 36] } as ApiLostGroup["by_day"] };
  assert.equal(groupText(gap).long, "0 of 36 seen in 9 photos. On 15 Dec, 40 of 44.");
  const two = { ...allDay, zero_days: ["2026-12-17", "2026-12-18"], by_day: { "2026-12-17": [8, 8], "2026-12-18": [36, 36] } as ApiLostGroup["by_day"], lost: 44 };
  assert.equal(groupText(two).long, "0 of 44 seen on 2 days.");
});

test("the photo's caption says in how many of the photos", () => {
  assert.equal(captionText(group()), "18 Dec 12:40. Missed here in 9 of the 11 photos with it.");
  const all = group({ picture: { ...group().picture!, lost_in: 15, there_in: 15 } });
  assert.equal(captionText(all), "18 Dec 12:40. Missed in all 15 photos where it was there.");
  const one = group({ picture: { ...group().picture!, lost_in: 1, there_in: 1 } });
  assert.equal(captionText(one), "18 Dec 12:40. Missed in the 1 photo where it was there.");
  assert.equal(captionText(group({ key: "something_else" })), "18 Dec 12:40. Called something else in 9 of 11 photos with it.");
  assert.equal(captionText(group({ picture: null })), null);
});

test("the small columns, oldest first", () => {
  assert.deepEqual(dayColumns(group()), [
    { day: "2026-12-10", lost: 0, of: 20, kind: "pale", height: 0, text: "0 of 20" },
    { day: "2026-12-11", lost: 45, of: 100, kind: "full", height: 45, text: "45 of 100" },
    { day: "2026-12-12", lost: 0, of: 0, kind: "none", height: 0, text: "none there" },
  ]);
  assert.equal(dayColumns(group({ by_day: { "2026-12-11": [1, 500] } }))[0].height, 6);
});

test("the button names the places", () => {
  assert.equal(seeText(group()), "See the 12 places");
  assert.equal(seeText(group({ places: 1 })), "See the place");
  assert.equal(seeText(allDay), "See the photos");
});

test("fewer than all its photos: said of this group, not as if the others counted it", () => {
  const some = group({ picture: { ...group().picture!, lost_in: 5, there_in: 10 } });
  assert.equal(captionText(some), "18 Dec 12:40. Missed here in 5 of the 10 photos with it.");
});
