import assert from "node:assert/strict";
import { test } from "node:test";
import { isNavActive } from "./sidebar-ui.ts";

test("the current page", () => {
  assert.equal(isNavActive("/dashboard", "/"), false);
  assert.equal(isNavActive("/dashboard", "/dashboard/"), true);
  assert.equal(isNavActive("/category", "/"), false);
  assert.equal(isNavActive("/settings", "/settings/"), true);
  assert.equal(isNavActive("/model", "/model"), true);
  assert.equal(isNavActive("/model", "/models/"), false);
});
