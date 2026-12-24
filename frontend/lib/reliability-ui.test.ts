// Unit tests for the reliability badge text (run: npm test). The badge itself is worked out by the backend.
import { test } from "node:test";
import assert from "node:assert/strict";
import { listReliability, NONE_RATED, reliabilityLine, reliabilitySentence } from "./reliability-ui.ts";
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
  assert.equal(reliabilityLine("high"), "Count reliability: high");
  assert.equal(reliabilityLine("low"), "Count reliability: low");
  assert.equal(reliabilityLine("insufficient"), "Count reliability: not rated");
});

test("under a list: once for all of its products", () => {
  assert.equal(listReliability(["low", "insufficient", "low", "high", "low"]), "Count reliability: low for 3 products, high for 1, not rated for 1. A product's card says why.");
  assert.equal(listReliability(["medium", "low"]), "Count reliability: low for 1 product, medium for 1. A product's card says why.");
  assert.equal(listReliability(["low", "low"]), "Count reliability: low for all 2 products. A product's card says why.");
  assert.equal(listReliability(["high"]), "Count reliability: high for 1 product. A product's card says why.");
  assert.equal(listReliability(["insufficient", "insufficient"]), NONE_RATED);
  assert.equal(listReliability([null, undefined]), null); // an older backend
});

test("on the product's card: one sentence with its numbers", () => {
  assert.equal(
    reliabilitySentence(rel({})),
    "Count reliability: low. In 9 photos that people checked in the last 14 days, the camera found 24% of the 21 units. Mostly mixed up with Slide Cheese 145g."
  );
  assert.equal(
    reliabilitySentence(rel({ badge: "high", found_right: 0.9, confused_as: null, true_units: 40, frames: 12 })),
    "Count reliability: high. In 12 photos that people checked in the last 14 days, the camera found 90% of the 40 units."
  );
  // a percent of a handful would say too much
  assert.equal(
    reliabilitySentence(rel({ badge: "insufficient", found_right: 0.9, true_units: 8, frames: 2 })),
    "Count reliability: not rated. People checked 2 photos of it in the last 14 days, too few to say."
  );
  assert.equal(
    reliabilitySentence(rel({ badge: "insufficient", found_right: null, true_units: 0, frames: 0, confused_as: null })),
    "Count reliability: not rated. Nobody checked a photo of it in the last 14 days."
  );
});
