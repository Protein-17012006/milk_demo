// Unit tests for the answers the team gives about a reading (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiValidation } from "./api-types";
import { answerPayload, checkedText, mergeReadings, nextUnanswered, replaceReading, savedText, wrongPayload } from "./reading-answer.ts";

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

test("an answer goes out with the keys of the very reading it is about", () => {
  const of = { ...reading, store_id: "S1", queue_key: "Q", reading_id: "RD-1", capture_id: "CAP-1" };
  const keys = { store_id: "S1", queue_key: "Q", reading_id: "RD-1", capture_id: "CAP-1", sku_id: reading.sku_id };
  assert.deepEqual(answerPayload(of, { action: "confirm" }), { ...keys, action: "confirm" });
  assert.deepEqual(answerPayload(of, { action: "correct", wrong: { kind: "number", units: 5 } }), {
    ...keys,
    action: "correct",
    corrected_unit_count: 5,
    discrepancy_category: "Count Mismatch",
  });
  assert.equal(answerPayload(of, { action: "correct", wrong: { kind: "number", units: 2 } }), null);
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
  assert.equal(savedText(7), "Saved. 7 left to check.");
  assert.equal(savedText(0), "Saved. All readings are checked.");
});

const item = (reading_id: string, sku_id = "A", frame = "old") => ({ reading_id, sku_id, frame });

test("a fresh queue renews the readings in hand and adds the new ones at the end", () => {
  const merged = mergeReadings([item("1"), item("2")], [item("3", "B", "new"), item("2", "A", "new")]);
  assert.deepEqual(merged, [item("1"), item("2", "A", "new"), item("3", "B", "new")]);
});

test("a replaced reading gives its place to the product's new one, once", () => {
  const list = [item("1"), item("2", "B"), item("9", "A", "new")];
  assert.deepEqual(replaceReading(list, 0, "9"), [item("9", "A", "new"), item("2", "B")]);
  // none waits in its place: it simply leaves
  assert.deepEqual(replaceReading(list, 1, null), [item("1"), item("9", "A", "new")]);
});

test("after an answer comes the next one nobody answered, then the end", () => {
  const list = [item("1"), item("2"), item("3")];
  assert.equal(nextUnanswered(list, new Set(["1"]), 0), 1);
  assert.equal(nextUnanswered(list, new Set(["1", "2"]), 0), 2);
  assert.equal(nextUnanswered(list, new Set(["1", "3"]), 2), 1);
  assert.equal(nextUnanswered(list, new Set(["1", "2", "3"]), 0), 3);
});
