// Unit tests for the reliability badge text (run: npm test). The badge itself is worked out by the backend.
import { test } from "node:test";
import assert from "node:assert/strict";
import { badgeLabel, badgePillText, reliabilityLine, reliabilitySentence, reliabilityText } from "./reliability-ui.ts";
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

test("badge labels", () => {
  assert.equal(badgeLabel("high"), "High");
  assert.equal(badgeLabel("medium"), "Medium");
  assert.equal(badgeLabel("low"), "Low");
  assert.equal(badgeLabel("insufficient"), "Not rated");
});

test("the details say what was found right, how many cans and frames, and what it is often read as", () => {
  assert.equal(reliabilityText(rel({})), "found right 24% · 21 cans · 9 frames · often read as Slide Cheese 145g");
});

test("nothing is said of a confusion that is not there, and singular counts read singular", () => {
  assert.equal(reliabilityText(rel({ confused_as: null, true_units: 1, frames: 1 })), "found right 24% · 1 can · 1 frame");
});

test("not enough samples gives the counts and no percent", () => {
  assert.equal(
    reliabilityText(rel({ badge: "insufficient", found_right: 0.9, true_units: 8, frames: 3 })),
    "Not rated yet: too few checked frames (8 cans, 3 frames)"
  );
  assert.equal(
    reliabilityText(rel({ badge: "insufficient", found_right: null, true_units: 0, frames: 0, confused_as: null })),
    "Not rated yet: too few checked frames (0 cans, 0 frames)"
  );
});

test("a SKU with no true cans to find shows no percent either", () => {
  assert.equal(reliabilityText(rel({ found_right: null })), "21 cans · 9 frames · often read as Slide Cheese 145g");
});

test("a pill with no column header above it says what it rates", () => {
  assert.equal(badgePillText("high"), "Reliability: High");
  assert.equal(badgePillText("low"), "Reliability: Low");
  assert.equal(badgePillText("insufficient"), "Reliability: not rated"); // short: the row has ~150 px for it
});

test("under a product's name: small words, lower case", () => {
  assert.equal(reliabilityLine("high"), "Reliability: high");
  assert.equal(reliabilityLine("low"), "Reliability: low");
  assert.equal(reliabilityLine("insufficient"), "Reliability: not rated");
});

test("on the product's card: one sentence with its numbers", () => {
  assert.equal(
    reliabilitySentence(rel({})),
    "Reliability: low. Found right 24% of 21 units in 9 photos the team checked in the last 14 days, often read as Slide Cheese 145g."
  );
  assert.equal(
    reliabilitySentence(rel({ badge: "high", found_right: 0.9, confused_as: null, true_units: 40, frames: 12 })),
    "Reliability: high. Found right 90% of 40 units in 12 photos the team checked in the last 14 days."
  );
  // a percent of a handful would say too much
  assert.equal(
    reliabilitySentence(rel({ badge: "insufficient", found_right: 0.9, true_units: 8, frames: 2 })),
    "Reliability: not rated. The team checked it in 2 photos in the last 14 days, too few to say."
  );
  assert.equal(
    reliabilitySentence(rel({ badge: "insufficient", found_right: null, true_units: 0, frames: 0, confused_as: null })),
    "Reliability: not rated. The team checked no photo of it in the last 14 days."
  );
});
