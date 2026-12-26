import { test } from "node:test";
import assert from "node:assert/strict";
import {
  blockOrder, dateRange, earlyScoreText, liveTitle, MODEL_RULES, modelPagePath, modelPhotosPath, noScoreText,
  oldScoreText, photosQuery, productName, sampleOf, shareText, shortName, topLine, versionName,
} from "./model-page.ts";

const score = (over = {}) => ({ from: "2026-12-10", to: "2026-12-18", photos_with_goods: 7, newest_labelled_photo: "2026-12-04", ...over });

test("a small sample is under 30 units or under 3 days, a pale one under 100 units or a day under 8 photos", () => {
  assert.equal(sampleOf({ of: 29 }), "few");
  assert.equal(sampleOf({ of: 500, days: 2 }), "few");
  assert.equal(sampleOf({ of: 30 }), "pale");
  assert.equal(sampleOf({ of: 99, days: 3 }), "pale");
  assert.equal(sampleOf({ of: 100, photos: 7 }), "pale");
  assert.equal(sampleOf({ of: 100, photos: 8, days: 3 }), "full");
});

test("few units are written as a count, more as a percent, none as unknown", () => {
  assert.equal(shareText(20, 20), "20 of 20");
  assert.equal(shareText(44, 44, { days: 2 }), "44 of 44");
  assert.equal(shareText(1456, 1819), "80%");
  assert.equal(shareText(90, 100, { days: 2 }), "90 of 100");
  assert.equal(shareText(0, 0), null);
  assert.equal(shareText(null, null), null);
});

test("a range of days is written once where it can", () => {
  assert.equal(dateRange("2026-12-10", "2026-12-18"), "10–18 Dec");
  assert.equal(dateRange("2026-12-18", "2026-12-18"), "18 Dec");
  assert.equal(dateRange("2026-11-26", "2026-12-04"), "26 Nov to 4 Dec");
});

test("the score's states have their own words", () => {
  assert.equal(noScoreText(score()), "No score yet: 7 of 30 photos count so far, the newest labelled one from 4 Dec.");
  assert.equal(noScoreText(score({ photos_with_goods: 0, newest_labelled_photo: null })), "No score yet: 0 of 30 photos labelled.");
  assert.equal(noScoreText(score({ photos_with_goods: 45 })), "No score yet: the photos that count are from fewer than 3 days, the newest labelled one from 4 Dec.");
  assert.equal(earlyScoreText(4), "Early score, 4 days");
  assert.equal(oldScoreText("2026-12-16"), "Score from photos up to 16 Dec. It may not hold today.");
});

const names = {
  cheese145: "Slide Cheese 145g",
  hot160: "Slide Hot & Spicy 160g",
  "T-0": "TH true MILK Sữa Tươi 180ml (Có đường)",
  "T-1": "TH true MILK Sữa Tươi Ít Đường 180ml",
};

test("products are written in full, or short where that names one of them", () => {
  assert.equal(productName("cheese145", names), "Slide Cheese 145g");
  assert.equal(productName("unheard", names), "unheard");
  assert.equal(shortName("hot160", names), "Hot & Spicy");
  assert.equal(shortName("T-0", names), "TH true MILK");
  assert.equal(shortName("T-0", names, ["T-0", "cheese145"]), "TH true MILK");
  assert.equal(shortName("T-0", names, ["T-0", "T-1"]), names["T-0"]);
});

test("the two versions on the page are named by their part, an older one keeps its name", () => {
  const page = { live_version: "v-live", version_before: { version: "v-before" }, candidate: { version: "v-new" } };
  assert.equal(versionName("v-live", page), "Live version");
  assert.equal(versionName("v-before", page), "Version before");
  assert.equal(versionName("v-new", page), "New version");
  assert.equal(versionName("train-1", page), "train-1");
  assert.equal(liveTitle("2026-12-10T11:40:51+07:00"), "Live version, since 10 Dec");
  assert.equal(liveTitle(null), "Live version");
});

const display = (at: string, visible = true) => ({
  camera_id: "C", store_id: "S", visible, since: at, last_visible_at: at, updated_at: at, open_time: "06:00", close_time: "22:00",
});

test("the top line says whether the camera counts, and what the page is about when it does not", () => {
  const now = new Date("2026-12-25T12:00:00+07:00");
  const quiet = topLine({ display: display("2026-12-18T16:40:00+07:00"), score: score() }, now);
  assert.equal(quiet.text, "Not counting. Last reading 16:40, 18 Dec (7 days ago)");
  assert.equal(quiet.more, "Everything below is about 10–18 Dec.");
  assert.equal(quiet.old, true);
  assert.equal(quiet.counting, false);
  const running = topLine({ display: display("2026-12-25T11:55:00+07:00"), score: score() }, now);
  assert.equal(running.text, "Counting. Last reading 11:55 (5 min ago)");
  assert.equal(running.more, null);
  assert.equal(running.counting, true);
  const night = topLine({ display: display("2026-12-25T21:55:00+07:00"), score: score() }, new Date("2026-12-25T23:00:00+07:00"));
  assert.equal(night.text, "Last reading 21:55 (1 h ago)");
  assert.equal(night.note, "closed until 06:00");
  assert.equal(topLine({ display: null, score: null }, now).text, "No reading yet");
});

test("a running candidate puts the version block right under the first card", () => {
  assert.deepEqual(blockOrder(null), ["score", "days", "rely", "version"]);
  assert.deepEqual(blockOrder({ now_status: "stopped" }), ["score", "days", "rely", "version"]);
  assert.deepEqual(blockOrder({ now_status: "running" }), ["score", "version", "days", "rely"]);
});

test("the two routes are asked with what is known", () => {
  assert.equal(modelPagePath(), "/model/page");
  assert.equal(modelPagePath("CAM A"), "/model/page?camera_id=CAM+A");
  assert.equal(modelPhotosPath({}), "/model/photos");
  assert.equal(modelPhotosPath({ cameraId: "C", version: "a+b", from: "2026-12-10", to: "2026-12-18" }), "/model/photos?camera_id=C&version=a%2Bb&from=2026-12-10&to=2026-12-18");
});

test("the photo window asks for the days its numbers were counted on", () => {
  const page = {
    camera_id: "C", live_version: "live",
    score: { from: "2026-12-10", to: "2026-12-18" },
    version_before: { version: "before", from: "2026-12-04", to: "2026-12-09" },
    days: [{ day: "2026-12-12", version: "live" }, { day: "2026-12-05", version: "before" }],
  };
  assert.deepEqual(photosQuery({}, page), { cameraId: "C", version: "live", from: "2026-12-10", to: "2026-12-18" });
  assert.deepEqual(photosQuery({ version: "before" }, page), { cameraId: "C", version: "before", from: "2026-12-04", to: "2026-12-09" });
  assert.deepEqual(photosQuery({ day: "2026-12-05" }, page), { cameraId: "C", version: "before", from: "2026-12-05", to: "2026-12-05" });
  assert.deepEqual(photosQuery({ day: "2026-12-12", version: "live" }, page), { cameraId: "C", version: "live", from: "2026-12-12", to: "2026-12-12" });
  assert.deepEqual(photosQuery({ version: "other" }, page), { cameraId: "C", version: "other", from: undefined, to: undefined });
});

test("the thresholds are the design's", () => {
  assert.deepEqual([MODEL_RULES.photos, MODEL_RULES.days, MODEL_RULES.fullDays, MODEL_RULES.runningDays], [30, 3, 7, 7]);
  assert.equal(MODEL_RULES.offHours, 24);
});

test("what the page is about is said only when no newer day is on it, and nothing is claimed after a failed read", () => {
  const page = (day: string) => ({ display: display("2026-12-18T21:55:00+07:00"), score: { from: "2026-12-10", to: "2026-12-18", state: "full" }, days: [{ day }] });
  const now = new Date("2026-12-23T10:00:00+07:00");
  assert.equal(topLine(page("2026-12-18") as never, now).more, "Everything below is about 10–18 Dec.");
  assert.equal(topLine(page("2026-12-21") as never, now).more, null);
  assert.equal(topLine({ ...page("2026-12-18"), score: { from: "2026-12-10", to: "2026-12-18", state: "none" } } as never, now).more, null);
  const unread = topLine(page("2026-12-18") as never, now, true);
  assert.ok(unread.text.startsWith("Last reading"), unread.text);
  assert.equal(unread.more, null);
  assert.equal(unread.counting, false);
});

test("no photo counts yet, though some are labelled", () => {
  assert.equal(noScoreText(score({ photos_with_goods: 0 })), "No score yet: 0 of 30 photos count so far, the newest labelled one from 4 Dec.");
  assert.equal(noScoreText(score({ photos_with_goods: 0, newest_labelled_photo: null })), "No score yet: 0 of 30 photos labelled.");
});
