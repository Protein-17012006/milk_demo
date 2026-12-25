// What counts as enough samples.
import { test } from "node:test";
import assert from "node:assert/strict";
import { enoughSamples } from "./accuracy.ts";

test("enough samples takes 10 frames, 2 days and 20 units", () => {
  assert.equal(enoughSamples({ frames: 9, days: 2, true_units: 50 }), false);
  assert.equal(enoughSamples({ frames: 10, days: 1, true_units: 50 }), false);
  assert.equal(enoughSamples({ frames: 10, days: 2, true_units: 19 }), false);
  assert.equal(enoughSamples({ frames: 10, days: 2, true_units: 20 }), true);
  assert.equal(enoughSamples({}), false);
});
