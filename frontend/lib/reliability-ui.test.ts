// Unit tests for the reliability badge text (run: npm test). The badge itself is worked out by the backend.
import { test } from "node:test";
import assert from "node:assert/strict";
import { reliabilityLine, reliabilitySentence } from "./reliability-ui.ts";
import type { ApiReliability } from "./api-types";

function rel(over: Partial<ApiReliability>): ApiReliability {
  return {
    badge: "low",
    named_right: 0.5,
    found_right: 0.24,
    true_units: 21,
    frames: 9,
    confused_as: "Slide Cheese 145g",
    ...over,
  };
}

test("under a product's name: small words, lower case", () => {
  assert.equal(reliabilityLine("high"), "Reliability: high");
  assert.equal(reliabilityLine("low"), "Reliability: low");
  assert.equal(reliabilityLine("insufficient"), "Reliability: not rated");
});

test("on the product's card: one sentence with its numbers", () => {
  assert.equal(
    reliabilitySentence(rel({})),
    "Reliability: low. Found right 24% of 21 units in 9 photos checked in the last 14 days, often read as Slide Cheese 145g."
  );
  assert.equal(
    reliabilitySentence(rel({ badge: "high", found_right: 0.9, confused_as: null, true_units: 40, frames: 12 })),
    "Reliability: high. Found right 90% of 40 units in 12 photos checked in the last 14 days."
  );
  // a percent of a handful would say too much
  assert.equal(
    reliabilitySentence(rel({ badge: "insufficient", found_right: 0.9, true_units: 8, frames: 2 })),
    "Reliability: not rated. It was checked in 2 photos in the last 14 days, too few to say."
  );
  assert.equal(
    reliabilitySentence(rel({ badge: "insufficient", found_right: null, true_units: 0, frames: 0, confused_as: null })),
    "Reliability: not rated. No photo of it was checked in the last 14 days."
  );
});
