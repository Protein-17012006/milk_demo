// Unit tests for the answers the team gives about a reading (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApiValidation } from "./api-types";
import {
  afterAnswer,
  afterQueue,
  afterReplaced,
  answerPayload,
  cardReading,
  checkedText,
  mergeReadings,
  nextUnanswered,
  replaceReading,
  savedText,
  startCheck,
  wrongOf,
  wrongPayload,
} from "./reading-answer.ts";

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
  assert.equal(savedText(153), "Saved. 153 left.");
  assert.equal(savedText(0), "Saved."); // the window itself says that all are checked
  assert.equal(savedText(), "Saved."); // one change opened alone
});

const item = (reading_id: string, sku_id = "A", frame = "old") => ({ reading_id, sku_id, frame });

test("a fresh queue renews the readings in hand and adds the new ones at the end", () => {
  const merged = mergeReadings([item("1"), item("2")], [item("3", "B", "new"), item("2", "A", "new")], new Set(["1"]));
  assert.deepEqual(merged, [item("1"), item("2", "A", "new"), item("3", "B", "new")]);
});

test("a reading someone else answered leaves the list, one of mine stays", () => {
  const merged = mergeReadings([item("1"), item("2"), item("3")], [item("3")], new Set(["1"]));
  assert.deepEqual(merged, [item("1"), item("3")]);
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

const right = { action: "confirm" } as const;
const queued = (reading_id: string, queue_key = `Q${reading_id}`) => ({ reading_id, queue_key });
const ids = (check: { list: { reading_id: string }[] }) => check.list.map((i) => i.reading_id);

test("the reading in the window was answered by someone else: the next one opens", () => {
  const check = afterAnswer(startCheck([queued("1"), queued("2"), queued("3")]), "1", right);
  assert.equal(check.current, "2");
  const after = afterQueue(check, [queued("3")]);
  assert.deepEqual([ids(after), after.current], [["1", "3"], "3"]);
});

test("a reading on its way to be saved is not taken away by the queue", () => {
  const after = afterQueue(startCheck([queued("1"), queued("2")]), [queued("2")], "1");
  assert.deepEqual([ids(after), after.current], [["1", "2"], "1"]);
});

test("a new doubtful reading after the last answer opens instead of 'all checked'", () => {
  const check = afterAnswer(startCheck([queued("1")]), "1", right);
  assert.equal(check.current, null);
  assert.equal(afterQueue(check, [queued("2")]).current, "2");
  assert.equal(afterQueue(check, []).current, null);
});

test("409 on a reading answered before: its old id is forgotten, so Back cannot lead to it", () => {
  let check = startCheck([queued("A", "K"), queued("B"), queued("C")]);
  check = afterAnswer(check, "A", right);
  const after = afterReplaced({ ...check, current: "A" }, queued("A", "K"), [queued("B"), queued("C"), queued("A2", "K")]);
  assert.deepEqual([ids(after), after.current, after.done, [...after.answers.keys()]], [["A2", "B", "C"], "A2", [], []]);
});

test("409 with nothing newer waiting: the next unanswered one opens", () => {
  const start = startCheck([queued("1"), queued("2"), queued("3")]);
  const check = { ...start, current: "2" };
  const after = afterReplaced(check, queued("2"), [queued("1"), queued("3")]);
  assert.deepEqual([ids(after), after.current], [["1", "3"], "3"]);
  // the queue may know the newer reading before the 409 is dealt with: it takes the old one's place
  const late = afterReplaced(afterQueue(check, [queued("1"), queued("3"), queued("2b", "Q2")]), queued("2"), [queued("1"), queued("3"), queued("2b", "Q2")]);
  assert.deepEqual([ids(late), late.current], [["1", "2b", "3"], "2b"]);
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

test("the shelf is read again while a reading is open: it stays, with what is being filled in, until it is answered", () => {
  const start = startCheck([queued("A", "KA"), queued("B", "KB")]);
  const reread = afterQueue(start, [queued("A2", "KA"), queued("B", "KB")]);
  assert.deepEqual([ids(reread), reread.current], [["A", "B"], "A"]); // not A2: nobody has seen it yet
  // once A is answered, its newer reading is one more to check
  const answered = afterQueue(afterAnswer(reread, "A", right), [queued("A2", "KA"), queued("B", "KB")]);
  assert.deepEqual([ids(answered), answered.current], [["A", "B", "A2"], "B"]);
  // a colleague answered it: nothing of that product waits any more, so it leaves
  const gone = afterQueue(start, [queued("B", "KB")]);
  assert.deepEqual([ids(gone), gone.current], [["B"], "B"]);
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
