// Shelf plan editor: which chosen products the camera has not seen clearly (lib/shelf-plan-ui.ts).
import assert from "node:assert/strict";
import { test } from "node:test";

import { notSeenChosen } from "./shelf-plan-ui.ts";

test("a chosen product missing from the last 7 days' sightings is listed; seen and unchosen ones are not", () => {
  const chosen = new Set(["Slide Cheese 145g", "Oreo Original 137g", "Kitkat 4F 41.5g"]);
  const seen = new Set(["Slide Cheese 145g", "Slide Original 145g"]);
  assert.deepEqual(notSeenChosen(chosen, seen), ["Kitkat 4F 41.5g", "Oreo Original 137g"]);
});

test("nothing chosen, or everything chosen was seen: no warning", () => {
  assert.deepEqual(notSeenChosen(new Set(), new Set(["Slide Cheese 145g"])), []);
  assert.deepEqual(notSeenChosen(new Set(["Slide Cheese 145g"]), new Set(["Slide Cheese 145g"])), []);
});
