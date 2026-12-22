// Unit tests for lib/shelf-ui.ts (run: npm test).
import { test } from "node:test";
import assert from "node:assert/strict";
import { blockedText, dashboardQuery, displayBanner } from "./shelf-ui.ts";

test("a blocked card says what to do", () => {
  assert.equal(blockedText("no_hours", "DEMO-S01"), "Set opening hours for DEMO-S01 in Settings");
  assert.equal(blockedText("no_previous"), "Needs the previous period's data to compare");
});

test("dashboard filters become the API query, leaving out what is not set", () => {
  assert.equal(
    dashboardQuery({ days: 14, storeId: "DEMO-S01", category: "Milk", kind: "alerts" }),
    "?days=14&store_id=DEMO-S01&category=Milk&kind=alerts"
  );
  assert.equal(dashboardQuery({ days: 7 }), "?days=7");
  assert.equal(dashboardQuery({}), "");
});

test("a banner for each camera that cannot see the display", () => {
  assert.equal(
    displayBanner([{ camera_id: "CAM-S01-A", store_id: "DEMO-S01", visible: false, since: "2026-11-23T20:45:10+07:00", last_visible_at: "2026-11-23T20:40:05+07:00" }]),
    "CAM-S01-A cannot see the display since 20:45 — numbers below are from the last check at 20:40"
  );
  assert.equal(displayBanner([]), null);
  assert.equal(
    displayBanner([{ camera_id: "CAM-S01-A", store_id: "DEMO-S01", visible: true, since: "2026-11-23T20:45:10+07:00", last_visible_at: "2026-11-23T20:45:10+07:00" }]),
    null
  );
});

test("the banner never says it cannot see since before the last time it saw", () => {
  // captures out of order: since 14:10 but last seen 14:12
  assert.equal(
    displayBanner([{ camera_id: "CAM-S01-A", store_id: "DEMO-S01", visible: false, since: "2026-11-21T14:10:00+07:00", last_visible_at: "2026-11-21T14:12:00+07:00" }]),
    "CAM-S01-A cannot see the display since 14:12 — numbers below are from the last check at 14:12"
  );
});

test("several cameras that cannot see the display get a line each", () => {
  const a = { store_id: "DEMO-S01", visible: false, since: "2026-11-23T20:45:00+07:00", last_visible_at: "2026-11-23T20:40:00+07:00" };
  assert.equal(
    displayBanner([{ camera_id: "A", ...a }, { camera_id: "B", ...a }]),
    "A cannot see the display since 20:45 — numbers below are from the last check at 20:40\nB cannot see the display since 20:45 — numbers below are from the last check at 20:40"
  );
});

test("a camera that never saw the display has no last check to point to", () => {
  assert.equal(
    displayBanner([{ camera_id: "A", store_id: "DEMO-S01", visible: false, since: "2026-11-23T20:45:00+07:00", last_visible_at: null }]),
    "A cannot see the display since 20:45 — there is no earlier check to show"
  );
});
