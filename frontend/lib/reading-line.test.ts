// The line under the title: when the shelf was last read, and whether that is old (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiDisplayStatus } from "./api-types.ts";
import { cameraText, openMinutes, readingOf, shelfHeading } from "./reading-line.ts";

const at = (text: string) => new Date(`${text}+07:00`);
const display = (over: Partial<ApiDisplayStatus> = {}): ApiDisplayStatus => ({
  camera_id: "CAM-S01-A",
  store_id: "DEMO-S01",
  visible: true,
  since: null,
  last_visible_at: "2026-12-18T16:40:29+07:00",
  updated_at: "2026-12-18T16:50:25+07:00",
  open_time: "06:00",
  close_time: "22:00",
  ...over,
});

test("only opening hours count towards the age that makes a number old", () => {
  assert.equal(openMinutes(at("2026-12-18T16:40:00"), at("2026-12-18T17:10:00"), "06:00", "22:00"), 30);
  // a night: 21:50 to 06:10 is 10 minutes before closing and 10 after opening
  assert.equal(openMinutes(at("2026-12-18T21:50:00"), at("2026-12-19T06:10:00"), "06:00", "22:00"), 20);
  assert.equal(openMinutes(at("2026-12-18T23:00:00"), at("2026-12-19T05:00:00"), "06:00", "22:00"), 0);
  assert.equal(openMinutes(at("2026-12-18T16:00:00"), at("2026-12-20T16:00:00"), "06:00", "22:00"), 2 * 16 * 60);
  // hours nobody set, or the wrong way round: every minute counts
  assert.equal(openMinutes(at("2026-12-18T21:50:00"), at("2026-12-19T06:10:00"), null, undefined), 500);
  assert.equal(openMinutes(at("2026-12-18T21:50:00"), at("2026-12-19T06:10:00"), "22:00", "06:00"), 500);
  assert.equal(openMinutes(at("2026-12-18T17:00:00"), at("2026-12-18T16:00:00"), "06:00", "22:00"), 0);
});

test("a reading of three minutes ago is fresh", () => {
  const r = readingOf([display({ updated_at: "2026-12-18T16:40:29+07:00" })], at("2026-12-18T16:43:40"));
  assert.deepEqual(r, { at: "2026-12-18T16:40:29+07:00", old: false, text: "Last reading 16:40 (3 min ago)", note: null });
  assert.equal(shelfHeading(r.old), "On the shelf now");
});

test("after 30 minutes of opening hours without a reading the numbers are old", () => {
  assert.equal(readingOf([display()], at("2026-12-18T17:10:29")).old, false);
  assert.equal(readingOf([display()], at("2026-12-18T17:11:30")).old, true);
  assert.equal(shelfHeading(true), "Last seen on the shelf");
});

test("a camera that is off for days: the day, the age, and nothing about a fault", () => {
  const noon = readingOf([display({ visible: false })], at("2026-12-23T12:00:00"));
  assert.deepEqual(noon, {
    at: "2026-12-18T16:40:29+07:00",
    old: true,
    text: "Last reading 16:40, 18 Dec (5 days ago)",
    note: null, // no photo arrives, so nobody can say what it shows
  });
  assert.equal(readingOf([display()], at("2026-12-23T05:30:00")).note, "closed until 06:00");
});

test("an ordinary night stays quiet", () => {
  const r = readingOf([display({ last_visible_at: "2026-12-18T21:55:00+07:00" })], at("2026-12-18T23:10:00"));
  assert.deepEqual([r.old, r.text, r.note], [false, "Last reading 21:55 (1 h ago)", "closed until 06:00"]);
  // five minutes after opening, before the first reading of the day
  assert.equal(readingOf([display({ last_visible_at: "2026-12-18T21:55:00+07:00" })], at("2026-12-19T06:05:00")).old, false);
});

test("photos still arrive but do not show the shelf: that much is known, so it is said", () => {
  const away = display({ visible: false, updated_at: "2026-12-18T17:35:00+07:00" });
  assert.equal(readingOf([away], at("2026-12-18T17:40:00")).note, "the photo does not show the shelf");
  assert.equal(readingOf([away], at("2026-12-18T17:51:00")).note, null); // the photos stopped too
  assert.equal(readingOf([{ ...away, updated_at: undefined }], at("2026-12-18T17:40:00")).note, null); // an older backend
});

test("the newest reading of the store's cameras counts, and another store's does not", () => {
  const cameras = [
    display({ last_visible_at: "2026-12-18T16:40:29+07:00" }),
    display({ camera_id: "CAM-S01-B", last_visible_at: "2026-12-18T16:45:10+07:00" }),
    display({ camera_id: "CAM-S02-A", store_id: "DEMO-S02", last_visible_at: "2026-12-18T17:00:00+07:00" }),
  ];
  assert.equal(readingOf(cameras, at("2026-12-18T17:01:00"), { storeId: "DEMO-S01" }).at, "2026-12-18T16:45:10+07:00");
  assert.equal(readingOf(cameras, at("2026-12-18T17:01:00")).at, "2026-12-18T17:00:00+07:00");
});

test("without a camera row the time of the newest stock row stands in; without that, no reading", () => {
  const r = readingOf([], at("2026-12-18T16:50:00"), { asOf: "2026-12-18T16:40:29+07:00" });
  assert.deepEqual([r.text, r.old], ["Last reading 16:40 (9 min ago)", false]);
  assert.deepEqual(readingOf(undefined, at("2026-12-18T16:50:00")), { at: null, old: true, text: "No reading yet", note: null });
  assert.equal(readingOf([display({ last_visible_at: null })], at("2026-12-18T16:50:00")).text, "No reading yet");
});

test("Settings: one line a camera", () => {
  assert.equal(cameraText("CAM-S01-A", display(), at("2026-12-23T12:00:00")), "Camera CAM-S01-A: last reading 16:40, 18 Dec (5 days ago)");
  assert.equal(cameraText("CAM-S01-B", undefined, at("2026-12-23T12:00:00")), "Camera CAM-S01-B: no reading yet");
});
