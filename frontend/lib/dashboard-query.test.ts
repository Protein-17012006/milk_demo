import assert from "node:assert/strict";
import { test } from "node:test";
import { dashboardQuery } from "./dashboard-query.ts";

test("the choices become the API's query, leaving out what is not set", () => {
  assert.equal(
    dashboardQuery({ days: 14, storeId: "DEMO-S01", category: "Milk", kind: "alerts" }),
    "?days=14&store_id=DEMO-S01&category=Milk&kind=alerts"
  );
  assert.equal(dashboardQuery({ days: 7, category: "" }), "?days=7");
  assert.equal(dashboardQuery({}), "");
});
