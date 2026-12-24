// Unit tests for the answers the team gives about a reading (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiValidation } from "./api-types";
import { answerPayload, cardReading, checkedText, savedText, wrongOf, wrongPayload } from "./reading-answer.ts";

const reading = { sku_id: "Slide Cheese 145g", unit_count: 2 };

test("a wrong reading says what was right, under the backend's names", () => {
  assert.deepEqual(wrongPayload({ kind: "product", sku: "Slide Original 145g" }, reading), {
    corrected_sku_id: "Slide Original 145g",
    discrepancy_category: "Wrong SKU",
  });
  assert.deepEqual(wrongPayload({ kind: "number", units: 3 }, reading), { corrected_unit_count: 3, discrepancy_category: "Count Mismatch" });
  assert.deepEqual(wrongPayload({ kind: "none" }, reading), {
    corrected_unit_count: 0,
    discrepancy_category: "Not on the shelf (false reading)",
  });
  assert.deepEqual(wrongPayload({ kind: "product", sku: "Slide Original 145g" }, { sku_id: "UNRECOGNIZED", unit_count: 1 }), {
    corrected_sku_id: "Slide Original 145g",
    discrepancy_category: "Unrecognized SKU",
  });
});

test("the same product or the same number again is nothing to save", () => {
  assert.equal(wrongPayload({ kind: "product", sku: reading.sku_id }, reading), null);
  assert.equal(wrongPayload({ kind: "number", units: 2 }, reading), null);
});

test("a correction goes out with the keys of the very reading it is about", () => {
  const of = { ...reading, store_id: "S1", reading_id: "RD-1", capture_id: "CAP-1" };
  const keys = { store_id: "S1", reading_id: "RD-1", capture_id: "CAP-1", sku_id: reading.sku_id };
  assert.deepEqual(answerPayload(of, { kind: "number", units: 5 }), {
    ...keys,
    action: "correct",
    corrected_unit_count: 5,
    discrepancy_category: "Count Mismatch",
  });
  assert.equal(answerPayload(of, { kind: "number", units: 2 }), null);
});

const now = new Date("2026-12-23T09:00:00+07:00");
const said = (over: Partial<ApiValidation>): ApiValidation => ({
  result: "",
  status: null,
  expected_label: reading.sku_id,
  mismatch_type: "None",
  reviewed_at: "2026-11-28T10:00:00+07:00",
  accuracy: null,
  ...over,
});
const text = (over: Partial<ApiValidation>) => checkedText(said(over), reading.sku_id, now);

test("what was answered about the reading on the card, with its time", () => {
  assert.equal(text({ answer: "right" }), "Checked: right. 10:00, 28 Nov");
  assert.equal(text({ answer: "unsure" }), "Checked: unsure. 10:00, 28 Nov");
  assert.equal(text({ answer: "not_ours" }), "Checked: not one of ours. 10:00, 28 Nov");
  assert.equal(
    text({ answer: "wrong", expected_label: "Slide Original 145g", mismatch_type: "Wrong SKU" }),
    "Checked: wrong, it is Slide Original 145g. 10:00, 28 Nov"
  );
  assert.equal(
    text({ answer: "wrong", mismatch_type: "Count Mismatch", corrected_unit_count: 3 }),
    "Checked: wrong, there are 3 units. 10:00, 28 Nov"
  );
  assert.equal(
    text({ answer: "wrong", mismatch_type: "Count Mismatch", corrected_unit_count: 1 }),
    "Checked: wrong, there is 1 unit. 10:00, 28 Nov"
  );
  assert.equal(
    text({ answer: "wrong", mismatch_type: "Not on the shelf (false reading)", corrected_unit_count: 0 }),
    "Checked: wrong, it is not on the shelf. 10:00, 28 Nov"
  );
  // an old correction that only named what kind of mistake it was
  assert.equal(text({ answer: "wrong", mismatch_type: "Partial Occlusion" }), "Checked: wrong. 10:00, 28 Nov");
});

test("nothing is said while nobody answered, or by a backend that sends no answer", () => {
  assert.equal(checkedText(undefined, reading.sku_id, now), null);
  assert.equal(text({}), null);
  assert.equal(text({ answer: null }), null);
});

test("after a save: how many are left", () => {
  assert.equal(savedText(153), "Saved. 153 left.");
  assert.equal(savedText(0), "Saved."); // the window itself says that all are checked
  assert.equal(savedText(), "Saved."); // one change opened alone
});

const cv = {
  store_id: "S1",
  reading_id: "RD-1",
  capture_id: "CAP-1",
  unit_count: 0, // counted down after the product was missed; the photo and its outlines stay
  bounding_box: [[0, 0, 1, 1], [1, 0, 1, 1], [2, 0, 1, 1], [3, 0, 1, 1]] as [number, number, number, number][],
};

test("the reading on a card counts the outlines in its photo, not the steadied number", () => {
  assert.deepEqual(cardReading(cv, "A"), { store_id: "S1", reading_id: "RD-1", capture_id: "CAP-1", sku_id: "A", unit_count: 4 });
  assert.equal(cardReading({ ...cv, reading_id: null }, "A"), null);
  assert.equal(cardReading({ ...cv, store_id: null }, "A"), null);
});

test("the form of a wrong reading says what is missing until it can be saved", () => {
  const says = (...[kind, sku = "", units = ""]: [Parameters<typeof wrongOf>[0], string?, string?]) => {
    const { wrong, missing } = wrongOf(kind, sku, units, reading);
    return missing ?? wrong;
  };
  assert.equal(says(null), "Choose what is wrong.");
  assert.equal(says("product"), "Choose the product.");
  assert.equal(says("number"), "Type the number of units.");
  assert.equal(says("number", "", "2"), "That is the number read.");
  assert.equal(says("number", "", "0"), "For none, choose: It is not on the shelf.");
  assert.equal(says("number", "", "120"), "Type a number from 1 to 99.");
  assert.deepEqual(says("number", "", "3"), { kind: "number", units: 3 });
  assert.deepEqual(says("product", "Slide Original 145g"), { kind: "product", sku: "Slide Original 145g" });
  assert.deepEqual(says("none"), { kind: "none" });
});
