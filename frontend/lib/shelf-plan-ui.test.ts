// The shelf plan in Settings: how products are grouped, what is warned about and what is sent (lib/shelf-plan-ui.ts).
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  notSeenChosen,
  notSeenTicked,
  planError,
  planGroups,
  planLines,
  planMatches,
  planToSave,
} from "./shelf-plan-ui.ts";

const product = (sku_id: string, brand?: string | null, subcategory?: string | null, category?: string | null) => ({
  sku_id,
  sku_name: sku_id,
  brand,
  subcategory,
  category,
});

test("a chosen product missing from the last 7 days' sightings is listed; seen and unchosen ones are not", () => {
  const chosen = new Set(["Slide Cheese 145g", "Oreo Original 137g", "Kitkat 4F 41.5g"]);
  const seen = new Set(["Slide Cheese 145g", "Slide Original 145g"]);
  assert.deepEqual(notSeenChosen(chosen, seen), ["Kitkat 4F 41.5g", "Oreo Original 137g"]);
});

test("lines are brand and subcategory A to Z, products A to Z inside them", () => {
  const lines = planLines([
    product("TH Fresh", "TH true MILK", "Fresh Milk"),
    product("Slide Original", "Slide", "Potato Crisps"),
    product("Slide Cheese", "Slide", "Potato Crisps"),
    product("Oreo", "Oreo", null, "Snacks"),
    product("Loose", null, null, null),
    product("No line", "Acme", null, null),
  ]);
  assert.deepEqual(
    lines.map((l) => [l.label, l.products.map((p) => p.sku_name)]),
    [
      ["Acme", ["No line"]],
      ["Oreo · Snacks", ["Oreo"]],
      ["Other", ["Loose"]],
      ["Slide · Potato Crisps", ["Slide Cheese", "Slide Original"]],
      ["TH true MILK · Fresh Milk", ["TH Fresh"]],
    ]
  );
});

test("the three groups of the editor follow the saved plan", () => {
  const products = ["d", "c", "b", "a"].map((s) => product(s));
  const groups = planGroups(products, {
    expected_skus: ["c", "a", "gone"],
    suggested: [{ sku_id: "b" }, { sku_id: "a" }, { sku_id: "unknown" }],
  });
  // a planned product the catalogue no longer has stays on the plan, named by its code
  assert.deepEqual(groups.onPlan.map((p) => p.sku_name), ["a", "c", "gone"]);
  assert.deepEqual(groups.seen.map((p) => p.sku_name), ["b"]);
  assert.deepEqual(groups.other.map((p) => p.sku_name), ["d"]);
});

test("warned: newly ticked and not seen in the last 7 days", () => {
  assert.deepEqual(notSeenTicked(["new", "old", "seen"], ["old"], ["seen"]), ["new"]);
  // a camera that saw nothing for 7 days is off: it says nothing about any one product
  assert.deepEqual(notSeenTicked(["new"], [], []), []);
});

test("what saving sends", () => {
  assert.deepEqual(planToSave(new Set(["a", "b"]), true), { body: { expected_skus: ["a", "b"] }, problem: null });
  assert.deepEqual(planToSave(["a"], false), { body: { expected_skus: ["a"] }, problem: null });
  // a store with no plan of its own and nothing ticked: only the hours are saved
  assert.deepEqual(planToSave([], false), { body: {}, problem: null });
  // never wipe a saved plan by unticking everything
  assert.deepEqual(planToSave([], true), { body: {}, problem: "Choose at least one product." });
});

test("errors in words", () => {
  assert.equal(planError("INVALID_HOURS", "x"), "The store has to close after it opens.");
  assert.equal(
    planError("UNKNOWN_SKU", "x"),
    "One of these products is not in the product list any more. Load the page again."
  );
  assert.equal(planError("NOTHING_SEEN", "x"), "Choose at least one product.");
  assert.equal(planError("FORBIDDEN", "Only an admin."), "Only an admin.");
});

test("the search of other products ignores case and Vietnamese marks", () => {
  assert.equal(planMatches("TH true MILK Sữa Tươi (Có đường)", "sua duong"), true);
  assert.equal(planMatches("Slide Cheese 145g", "  "), true);
  assert.equal(planMatches("Slide Cheese 145g", "oreo"), false);
});
