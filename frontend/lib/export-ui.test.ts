import assert from "node:assert/strict";
import { test } from "node:test";
import { earliestExportDay, exportDoneText, exportRangeError, exportStart } from "./export-ui.ts";

const NOW = new Date("2026-11-26T13:40:00Z"); // 20:40 on 26/11 in UTC+7

test("the panel opens on the day of the last reading", () => {
  assert.equal(earliestExportDay(NOW), "2026-11-20");
  assert.deepEqual(exportStart(NOW, "2026-11-26T20:35:10+07:00"), { range: { from: "2026-11-26", to: "2026-11-26" }, nothing: null });
  assert.deepEqual(exportStart(NOW, "2026-11-20T21:55:00+07:00"), { range: { from: "2026-11-20", to: "2026-11-20" }, nothing: null });
});

test("a last reading older than the days that are kept leaves nothing to export", () => {
  assert.deepEqual(exportStart(NOW, "2026-11-19T21:55:00+07:00"), { range: null, nothing: "Nothing to export: the last reading is of 19 Nov." });
  assert.deepEqual(exportStart(NOW, null), { range: null, nothing: "Nothing to export: there is no reading yet." });
});

test("a range is checked before anything is sent", () => {
  assert.equal(exportRangeError({ from: "2026-11-20", to: "2026-11-26" }, NOW), null);
  assert.equal(exportRangeError({ from: "2026-11-26", to: "2026-11-26" }, NOW), null);
  assert.equal(exportRangeError({ from: "", to: "2026-11-26" }, NOW), "Choose the first and the last day.");
  assert.equal(exportRangeError({ from: "2026-11-26", to: "2026-11-25" }, NOW), "The first day is after the last day.");
  assert.equal(exportRangeError({ from: "2026-11-26", to: "2026-11-27" }, NOW), "The last day is in the future.");
  assert.equal(
    exportRangeError({ from: "2026-11-19", to: "2026-11-26" }, NOW),
    "Readings are kept for 7 days. Choose days from 20 Nov on."
  );
});

test("the closing line says what was downloaded", () => {
  assert.equal(exportDoneText(9819, { from: "2026-11-24", to: "2026-11-26" }), "Downloaded 9,819 rows for 24 Nov to 26 Nov.");
  assert.equal(exportDoneText(1, { from: "2026-11-26", to: "2026-11-26" }), "Downloaded 1 row for 26 Nov.");
  assert.equal(
    exportDoneText(0, { from: "2026-11-26", to: "2026-11-26" }),
    "No reading on 26 Nov: the file has only its header row."
  );
  assert.equal(
    exportDoneText(0, { from: "2026-11-24", to: "2026-11-26" }),
    "No reading from 24 Nov to 26 Nov: the file has only its header row."
  );
});
