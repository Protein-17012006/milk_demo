// How every page writes a time (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { ageText, bucketIso, dayText, ictClock, ictDay, timeText } from "./time.ts";

const NOW = new Date("2026-12-22T22:30:00Z"); // 05:30 on 23 Dec in UTC+7

test("the day and the clock are the store's (UTC+7), wherever the browser is", () => {
  assert.equal(ictDay(NOW), "2026-12-23");
  assert.equal(ictClock(NOW), "05:30");
  assert.equal(dayText("2026-12-18"), "18 Dec");
  assert.equal(dayText("2027-01-01T06:05:00+07:00"), "1 Jan");
});

test("a time of today leaves the day out", () => {
  assert.equal(timeText("2026-12-23T05:10:00+07:00", NOW), "05:10");
  assert.equal(timeText("2026-12-18T16:40:29+07:00", NOW), "16:40, 18 Dec");
  // 23:55 the evening before is another day, though it is only hours ago
  assert.equal(timeText("2026-12-22T23:55:00+07:00", NOW), "23:55, 22 Dec");
});

test("age: minutes and hours today, then days by the calendar", () => {
  assert.equal(ageText("2026-12-23T05:29:40+07:00", NOW), "just now");
  assert.equal(ageText("2026-12-23T05:31:00+07:00", NOW), "just now"); // the camera's clock runs a little ahead
  assert.equal(ageText("2026-12-23T05:27:00+07:00", NOW), "3 min ago");
  assert.equal(ageText("2026-12-23T03:10:00+07:00", NOW), "2 h ago");
  assert.equal(ageText("2026-12-22T21:55:00+07:00", NOW), "yesterday");
  assert.equal(ageText("2026-12-18T16:40:29+07:00", NOW), "5 days ago"); // 18 to 23 December
  assert.equal(ageText("2026-12-18T16:40:29+07:00", new Date("2027-01-01T05:00:00Z")), "14 days ago");
});

test("a 5-minute bucket of the backend reads as a time", () => {
  assert.equal(bucketIso("20261218-1515"), "2026-12-18T15:15:00+07:00");
  assert.equal(timeText(bucketIso("20261218-1515"), NOW), "15:15, 18 Dec");
});
