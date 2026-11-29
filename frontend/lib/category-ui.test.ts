// Categories come from the SKU Master, not from a fixed list (lib/category-ui.ts).
import assert from "node:assert/strict";
import { test } from "node:test";

import { categoryFilterOptions, categoryOf, categoryOptionsFrom } from "./category-ui.ts";

test("a row keeps its SKU Master category; a row without one goes under Other", () => {
  assert.equal(categoryOf("Biscuits"), "Biscuits");
  assert.equal(categoryOf("Snacks"), "Snacks");
  assert.equal(categoryOf("  Milk "), "Milk");
  assert.equal(categoryOf(null), "Other");
  assert.equal(categoryOf(""), "Other");
});

test("the Category page filter lists the categories its rows carry, Other last", () => {
  assert.deepEqual(categoryFilterOptions(["Snacks", "Milk", "Other", "Biscuits", "Milk"]), [
    "All",
    "Biscuits",
    "Milk",
    "Snacks",
    "Other",
  ]);
  assert.deepEqual(categoryFilterOptions([]), ["All"]);
});

test("the Dashboard filter offers every category the products carry, and none it cannot send", () => {
  assert.deepEqual(categoryOptionsFrom(["Snacks", "Milk", "Biscuits", null, "", " Milk ", undefined]), [
    "All Categories",
    "Biscuits",
    "Milk",
    "Snacks",
  ]);
  assert.deepEqual(categoryOptionsFrom([]), ["All Categories"]);
});
