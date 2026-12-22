import assert from "node:assert/strict";
import { test } from "node:test";
import { count, signed } from "./format.ts";

test("a count carries its word, one or many", () => {
  assert.equal(count(1, "unit"), "1 unit");
  assert.equal(count(0, "unit"), "0 units");
  assert.equal(count(1204, "row"), "1,204 rows");
  assert.equal(count(1, "category", "categories"), "1 category");
  assert.equal(count(3, "category", "categories"), "3 categories");
});

test("a change shows its sign, with a real minus", () => {
  assert.equal(signed(4), "+4");
  assert.equal(signed(-1), "−1");
  assert.equal(signed(0), "+0");
});
