// The shelf plan in Settings: how products are grouped, what is warned about and what is sent (lib/shelf-plan-ui.ts).
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  hoursProblem,
  notImported,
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
  // so does one the camera saw that is not in the list yet: it is counted, so it is shown
  assert.deepEqual(groups.seen.map((p) => p.sku_name), ["b", "unknown"]);
  assert.deepEqual(groups.other.map((p) => p.sku_name), ["d"]);
});

test("a product not in the SKU master is shown but cannot be saved", () => {
  const products = [{ ...product("a"), in_sku_master: true }, { ...product("new"), in_sku_master: false }];
  const groups = planGroups(products, { expected_skus: ["a", "gone"], suggested: [{ sku_id: "unseen" }] });
  assert.deepEqual([...notImported(groups)].sort(), ["gone", "new", "unseen"]);
});

test("warned: newly ticked and not seen in the last 7 days", () => {
  assert.deepEqual(notSeenTicked(["new", "old", "seen"], ["old"], ["seen"]), ["new"]);
  // a camera that saw nothing for 7 days is off: it says nothing about any one product
  assert.deepEqual(notSeenTicked(["new"], [], []), []);
});

test("what saving sends", () => {
  const saved = { skus: ["a", "b"], source: "saved" as const };
  assert.deepEqual(planToSave(["a", "c"], saved), { body: { expected_skus: ["a", "c"] }, problem: null });
  assert.deepEqual(planToSave(["a"], saved), { body: { expected_skus: ["a"] }, problem: null });
  // never wipe a saved plan by unticking everything
  assert.deepEqual(planToSave([], saved), { body: {}, problem: "Choose at least one product." });
});

test("the ticks as they were when the editor opened: only the hours are sent", () => {
  // sending them would freeze an automatic list into a plan that no longer follows the shelf
  assert.deepEqual(planToSave(["b", "a"], { skus: ["a", "b"], source: "suggested" }), { body: {}, problem: null });
  assert.deepEqual(planToSave(["a", "b"], { skus: ["a", "b"], source: "saved" }), { body: {}, problem: null });
  // a changed tick of the automatic list does make it a plan
  assert.deepEqual(planToSave(["a"], { skus: ["a", "b"], source: "suggested" }), {
    body: { expected_skus: ["a"] },
    problem: null,
  });
  // automatic with nothing ticked: only the hours are saved
  assert.deepEqual(planToSave([], { skus: ["a"], source: "suggested" }), { body: {}, problem: null });
  assert.deepEqual(planToSave([], { skus: [], source: "suggested" }), { body: {}, problem: null });
});

test("a code the server would refuse is never sent", () => {
  const locked = new Set(["x"]);
  const opened = { skus: ["a", "x"], source: "suggested" as const };
  assert.deepEqual(planToSave(["a", "x", "b"], opened, locked), {
    body: { expected_skus: ["a", "b"] },
    problem: null,
  });
  assert.deepEqual(planToSave(["x"], opened, locked), { body: {}, problem: null });
  assert.deepEqual(planToSave(["x"], { skus: ["a", "x"], source: "saved" }, locked), {
    body: {},
    problem: "Choose at least one product.",
  });
});

test("both times are needed before anything is sent", () => {
  const need = "Set both the opening and the closing time.";
  assert.equal(hoursProblem("", ""), need);
  assert.equal(hoursProblem("06:00", ""), need);
  assert.equal(hoursProblem("", "22:00"), need);
  assert.equal(hoursProblem("06:00", "22:00"), null);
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
