// Unit tests for the Model page's Live health chart (run: npm test). Expected values are worked out by hand.
import { test } from "node:test";
import assert from "node:assert/strict";
import type { ApiModelHealthItem } from "./api-types";
import { duplicateText, formatHealth, healthChart, lastHourIso, latestHealth, signRows, spanText } from "./health-ui.ts";

/** One camera-hour as GET /model/health returns it; fields the test does not set are absent, as for an hour with no box. */
function hour(camera_id: string, h: string, fields: Partial<ApiModelHealthItem> = {}): ApiModelHealthItem {
  return { camera_id, hour: h, captures: 1, ...fields };
}

test("hours without captures stay empty, so the line breaks there instead of joining far-apart hours", () => {
  const chart = healthChart(
    [hour("CAM-A", "20261122-23", { conf_median: 0.37 }), hour("CAM-A", "20261123-01", { conf_median: 0.77 })],
    "conf_median"
  );
  assert.deepEqual(chart.cameras, ["CAM-A"]);
  assert.deepEqual(chart.rows, [
    { hour: "20261122-23", label: "23:00, 22 Nov", "CAM-A": 0.37 },
    { hour: "20261123-00", label: "00:00, 23 Nov", "CAM-A": null },
    { hour: "20261123-01", label: "01:00, 23 Nov", "CAM-A": 0.77 },
  ]);
});

test("a share is drawn as a percentage", () => {
  const chart = healthChart([hour("CAM-A", "20261123-12", { flagged_row_pct: 0.25 })], "flagged_row_pct");
  assert.equal(chart.rows[0]["CAM-A"], 25);
});

test("each camera gets its own line", () => {
  const chart = healthChart(
    [
      hour("CAM-B", "20261123-10", { captures: 5 }),
      hour("CAM-A", "20261123-10", { captures: 7 }),
      hour("CAM-B", "20261123-11", { captures: 9 }),
    ],
    "captures"
  );
  assert.deepEqual(chart.cameras, ["CAM-A", "CAM-B"]);
  assert.deepEqual(chart.rows, [
    { hour: "20261123-10", label: "10:00, 23 Nov", "CAM-A": 7, "CAM-B": 5 },
    { hour: "20261123-11", label: "11:00, 23 Nov", "CAM-A": null, "CAM-B": 9 },
  ]);
});

test("no health items give an empty chart", () => {
  assert.deepEqual(healthChart([], "conf_median"), { cameras: [], rows: [] });
});

test("the latest value comes from the last hour that has one", () => {
  // conf_median is absent in an hour whose captures found no box
  const items = [hour("CAM-A", "20261123-21", { conf_median: 0.33 }), hour("CAM-A", "20261123-22")];
  assert.deepEqual(latestHealth(items, "conf_median"), [
    { camera: "CAM-A", hour: "20261123-21", label: "21:00, 23 Nov", value: 0.33 },
  ]);
});

test("the latest share is a percentage too", () => {
  assert.deepEqual(latestHealth([hour("CAM-A", "20261123-22", { flagged_row_pct: 0.5 })], "flagged_row_pct"), [
    { camera: "CAM-A", hour: "20261123-22", label: "22:00, 23 Nov", value: 50 },
  ]);
});

test("values are shown with their units", () => {
  assert.equal(formatHealth("conf_median", 0.1666), "0.17");
  assert.equal(formatHealth("flagged_row_pct", 96.4), "96%");
  assert.equal(formatHealth("jitter", 1.62), "1.6 units");
  assert.equal(formatHealth("processing_ms_median", 188.6), "189 ms");
  assert.equal(formatHealth("captures", 63), "63");
  assert.equal(formatHealth("conf_median", null), "—");
});

test("each sign gives its last hour and its lowest to highest over the days read", () => {
  const now = new Date("2026-12-23T09:00:00+07:00");
  const items = [
    hour("CAM-A", "20261210-09", { conf_median: 0.61, jitter: 0, processing_ms_median: 180, captures: 12 }),
    hour("CAM-A", "20261215-10", { conf_median: 0.84, captures: 60 }),
    hour("CAM-A", "20261218-16", { conf_median: 0.72, captures: 48 }),
  ];
  const rows = signRows(items, now);
  assert.deepEqual(rows.map((r) => r.label), ["Median confidence", "Flagged readings", "Count jumps", "Time per image", "Captures per hour"]);
  assert.deepEqual(rows[0].values, [{ camera: "CAM-A", last: "0.72", at: null, range: "0.61–0.84" }]);
  assert.deepEqual(rows[1].values, []); // no hour had a share
  // the only number is older than the last counted hour, so it says which hour it is of
  assert.deepEqual(rows[2].values, [{ camera: "CAM-A", last: "0.0 units", at: "09:00, 10 Dec", range: "0.0 units" }]);
  assert.ok(rows.every((r) => r.good.length > 0));
});

test("a last hour without boxes never passes off an earlier hour's number as its own", () => {
  const items = [hour("CAM-A", "20261218-15", { conf_median: 0.97 }), hour("CAM-A", "20261218-16")];
  const rows = signRows(items, new Date("2026-12-18T17:00:00+07:00"));
  assert.deepEqual(rows[0].values, [{ camera: "CAM-A", last: "0.97", at: "15:00", range: "0.97" }]);
});

test("the last counted hour as a time", () => {
  assert.equal(lastHourIso([hour("CAM-A", "20261218-16"), hour("CAM-B", "20261217-09")]), "2026-12-18T16:00:00+07:00");
  assert.equal(lastHourIso([]), null);
});

test("boxes drawn twice are said only when there are any", () => {
  assert.equal(duplicateText([hour("CAM-A", "20261218-16", { duplicate_pairs: 0 })]), null);
  assert.equal(
    duplicateText([hour("CAM-A", "20261210-09", { duplicate_pairs: 1 }), hour("CAM-A", "20261218-16", { duplicate_pairs: 2 })]),
    "3 pairs of boxes sat on the same unit in the last 14 days; it should be 0."
  );
});

test("a range says its unit once", () => {
  assert.equal(spanText("89 ms", "270 ms"), "89–270 ms");
  assert.equal(spanText("0.0 units", "2.7 units"), "0.0–2.7 units");
  assert.equal(spanText("0%", "100%"), "0–100%");
  assert.equal(spanText("0.61", "0.84"), "0.61–0.84");
  assert.equal(spanText("4%", "4%"), "4%");
});
