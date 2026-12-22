// The words of the landing page: no number, quote or rating, no promise that every face is blurred.
import assert from "node:assert/strict";
import { test } from "node:test";
import { LANDING } from "./landing-ui.ts";

const words = (value: unknown): string[] =>
  typeof value === "string" ? [value] : Object.values(value as object).flatMap(words);

test("the landing page makes no claim a number or a quote would carry", () => {
  const all = words(LANDING).join(" ");
  assert.doesNotMatch(all, /\d/);
  assert.doesNotMatch(all, /[%"“”★]/);
  assert.doesNotMatch(all, /every face/i);
});

test("the four stock states are all told, in the agreed order", () => {
  assert.deepEqual(
    LANDING.states.map((s) => s.status),
    ["IN_STOCK", "LOW", "OOS", "NOT_IN_VIEW"]
  );
});

test("the words are the agreed ones", () => {
  assert.equal(LANDING.title, "What is on the shelf, and what has run out");
  assert.equal(LANDING.steps.length, 3);
  assert.equal(LANDING.privacyTitle, "People in the picture");
});
