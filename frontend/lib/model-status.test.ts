import assert from "node:assert/strict";
import { test } from "node:test";
import { runStatus, storesStamp } from "./model-status.ts";

const NOW = new Date("2026-11-26T13:40:00Z"); // 20:40 on 26/11 in UTC+7
const HOURS = { open_time: "06:00", close_time: "22:00" };
const at = (last_capture_timestamp: string | null, hours: object = HOURS) => ({ last_capture_timestamp, ...hours });

test("a photo of the last 15 minutes means it is running", () => {
  assert.deepEqual(runStatus(at("2026-11-26T20:37:10+07:00"), NOW), {
    tone: "running",
    text: "Camera and worker: last photo 20:37 (2 min ago)",
  });
});

test("no new photo while the store is open is flagged, without guessing why", () => {
  assert.deepEqual(runStatus(at("2026-11-26T15:45:23+07:00"), NOW), {
    tone: "stopped",
    text: "Camera and worker: last photo 15:45 (4 h ago)",
  });
});

test("at night a photo of the evening before is nothing to worry about", () => {
  const early = new Date("2026-11-26T22:10:00Z"); // 05:10 on 27/11 in UTC+7
  assert.deepEqual(runStatus(at("2026-11-26T21:58:02+07:00"), early), {
    tone: "quiet",
    text: "Camera and worker: last photo 21:58, 26 Nov (yesterday)",
  });
});

test("a photo older than a day is flagged whether the store is open or closed", () => {
  const night = new Date("2026-11-26T18:00:00Z"); // 01:00 on 27/11, closed
  const old = at("2026-11-23T09:00:00+07:00");
  assert.equal(runStatus(old, night).tone, "stopped");
  assert.deepEqual(runStatus(old, NOW), {
    tone: "stopped",
    text: "Camera and worker: last photo 09:00, 23 Nov (3 days ago)",
  });
  assert.equal(runStatus(at("2026-11-23T09:00:00+07:00", {}), NOW).tone, "stopped");
});

test("without usable opening hours a photo of today says only when it was", () => {
  assert.equal(runStatus(at("2026-11-26T15:45:23+07:00", {}), NOW).tone, "quiet");
  // hours written the wrong way round are not "open all day"
  assert.equal(runStatus(at("2026-11-26T15:45:23+07:00", { open_time: "22:00", close_time: "06:00" }), NOW).tone, "quiet");
});

test("no photo at all", () => {
  assert.deepEqual(runStatus(at(null), NOW), { tone: "none", text: "Camera and worker: no photo in the last 7 days" });
});

test("an open page reads the stores again every five minutes, so the age of the last photo stays true", () => {
  const at = (time: string) => storesStamp(0, new Date(`2026-12-18T${time}+07:00`));
  assert.equal(at("13:35:00"), at("13:39:59"));
  assert.notEqual(at("13:39:59"), at("13:40:00"));
  assert.notEqual(storesStamp(1, new Date(0)), storesStamp(0, new Date(0))); // a save in the labeller
});
