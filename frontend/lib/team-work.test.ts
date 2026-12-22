// The team's waiting work: one name each, and what is counted (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import { alertsToConfirm, alertsText, framesText, readingsText, readingsToCheck, waitingRows } from "./team-work.ts";

test("one name for each kind of work", () => {
  assert.equal(readingsText(8), "8 readings to check");
  assert.equal(readingsText(1), "1 reading to check");
  assert.equal(framesText(411), "411 frames to label");
  assert.equal(alertsText({ n: 95, more: false }), "95 alerts to confirm");
  assert.equal(alertsText({ n: 200, more: true }), "200+ alerts to confirm");
});

test("the rows on Home: nothing for 0, a dash for a count that could not be read", () => {
  assert.deepEqual(waitingRows({ readings: 8, frames: 0, alerts: { n: 95, more: false } }), [
    { key: "readings", n: "8", text: "readings to check", href: "/category/?check=1" },
    { key: "alerts", n: "95", text: "alerts to confirm", href: "/dashboard/#what-changed" },
  ]);
  assert.deepEqual(waitingRows({ readings: 1, frames: null, alerts: { n: 0, more: false } }), [
    { key: "readings", n: "1", text: "reading to check", href: "/category/?check=1" },
    { key: "frames", n: "—", text: "frames to label", href: "/label/" },
  ]);
  assert.deepEqual(waitingRows({ readings: 0, frames: 0, alerts: { n: 0, more: false } }), []);
  // the newest 200 are answered and older ones are left: nobody counted those, and they still wait
  assert.deepEqual(waitingRows({ readings: 0, frames: 0, alerts: { n: 0, more: true } }).map((r) => [r.key, r.n]), [["alerts", "—"]]);
  assert.equal(waitingRows({ readings: 0, frames: 0, alerts: { n: 200, more: true } })[0].n, "200+");
});

test("a reading waits until it is answered, and only while its photo is kept", () => {
  const row = (status: string, at: string, frame_presigned_url: string | null = "https://photo") => ({ status, capture_timestamp: at, frame_presigned_url });
  const items = [
    row("Chờ duyệt", "2026-12-17T17:05:04+07:00"),
    row("Đã xác nhận", "2026-12-18T10:00:00+07:00"),
    row("Đã sửa", "2026-12-18T10:00:00+07:00"),
    row("Không chắc", "2026-12-18T10:00:00+07:00"),
    row("Không phải hàng mình", "2026-12-18T10:00:00+07:00"),
    row("Chờ duyệt", "2026-12-18T16:35:28+07:00"),
    row("Chờ duyệt", "2026-12-18T09:00:00+07:00", null),
  ];
  assert.deepEqual(readingsToCheck(items).map((i) => i.capture_timestamp), ["2026-12-18T16:35:28+07:00", "2026-12-17T17:05:04+07:00"]);
});

test("a restock is not an alert, and an answered alert no longer waits", () => {
  const items = [{ type: "LOW_STOCK" }, { type: "RESTOCKED" }, { type: "OOS", verdict: "unsure" }, { type: "DEPLETED" }];
  assert.deepEqual(alertsToConfirm(items), [items[0], items[3]]);
});
