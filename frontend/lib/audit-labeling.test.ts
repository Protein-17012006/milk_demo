// Unit tests for labelling one frame on the Model page (run: npm test). Expected values are worked out by hand.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  canSave,
  flavourForKey,
  labelQueueOrder,
  missedPointFor,
  nextVerdict,
  relabelQueue,
  showsModelTotals,
  toPayload,
  totalsBySku,
  withArrivals,
} from "./audit-labeling.ts";
import type { BoxLabel, RelabelCandidate } from "./audit-labeling.ts";

const twoHot = [
  { box_id: 1, sku_id: "hot160" },
  { box_id: 2, sku_id: "hot160" },
];

test("a click walks a box through every verdict and back to unlabelled", () => {
  assert.equal(nextVerdict(null), "correct");
  assert.equal(nextVerdict("correct"), "wrong_sku");
  assert.equal(nextVerdict("wrong_sku"), "not_product");
  assert.equal(nextVerdict("not_product"), "out_of_scope");
  assert.equal(nextVerdict("out_of_scope"), null);
});

test("totals per SKU count right boxes, relabelled boxes and missed units", () => {
  const labels: Record<number, BoxLabel> = {
    1: { verdict: "correct", trueSku: null },
    2: { verdict: "wrong_sku", trueSku: "original145" },
  };
  assert.deepEqual(totalsBySku(twoHot, labels, [{ sku_id: "hot160" }]), {
    hot160: { model: 2, truth: 2 },
    original145: { model: 0, truth: 1 },
  });
});

test("an UNRECOGNIZED box judged right counts for no SKU", () => {
  const labels: Record<number, BoxLabel> = { 1: { verdict: "correct", trueSku: null } };
  assert.deepEqual(totalsBySku([{ box_id: 1, sku_id: null }], labels, []), {});
});

test("save needs a verdict on every box and the right SKU on wrong ones", () => {
  assert.equal(canSave(twoHot, { 1: { verdict: "correct", trueSku: null } }, true), false);
  assert.equal(
    canSave(twoHot, {
      1: { verdict: "correct", trueSku: null },
      2: { verdict: "wrong_sku", trueSku: null },
    }, true),
    false
  );
  assert.equal(
    canSave(twoHot, {
      1: { verdict: "correct", trueSku: null },
      2: { verdict: "not_product", trueSku: null },
    }, true),
    true
  );
  assert.equal(canSave([], {}, true), true); // a frame with no boxes is saved with its missed units only
});

test("the payload sends the right SKU only for wrong boxes and rounds the missed points", () => {
  const labels: Record<number, BoxLabel> = {
    1: { verdict: "correct", trueSku: "ignored" },
    2: { verdict: "wrong_sku", trueSku: "original145" },
  };
  assert.deepEqual(toPayload(labels, [{ sku_id: "hot160", x: 940.6, y: 400.2 }]), {
    verdicts: [
      { box_id: 1, verdict: "correct" },
      { box_id: 2, verdict: "wrong_sku", true_sku_id: "original145" },
    ],
    missed: [{ sku_id: "hot160", x: 941, y: 400 }],
    misses_checked: true,
  });
});

test("a click goes from not our SKU to out of scope, then back to unlabelled", () => {
  assert.equal(nextVerdict("not_product"), "out_of_scope");
  assert.equal(nextVerdict("out_of_scope"), null);
});

test("save needs every box labelled and the missed-cans check", () => {
  const boxes = [{ box_id: 1, sku_id: "hot160" }];
  const labels = { 1: { verdict: "out_of_scope" as const, trueSku: null } };
  assert.equal(canSave(boxes, labels, false), false);
  assert.equal(canSave(boxes, labels, true), true);
});

test("an out-of-scope box counts neither for the model nor for the truth", () => {
  assert.deepEqual(totalsBySku([{ box_id: 1, sku_id: "cheese145" }], { 1: { verdict: "out_of_scope", trueSku: null } }, []), {});
});

test("Relabel them opens the done scoring frames labelled before rule B, oldest first", () => {
  const frame = (audit_id: string, capture_timestamp: string, fields: Partial<RelabelCandidate> = {}) =>
    ({ audit_id, capture_timestamp, purpose: "scoring", status: "done", label_rule: null, ...fields }) as RelabelCandidate;
  assert.deepEqual(
    relabelQueue([
      frame("AUD-20261124-12", "2026-11-24T12:05:00+07:00"),
      frame("AUD-20261123-17", "2026-11-23T17:44:38+07:00"),
      frame("AUD-20261123-18", "2026-11-23T18:49:00+07:00", { label_rule: "B" }), // already under rule B
      frame("AUD-20261123-19", "2026-11-23T19:13:00+07:00", { label_rule: "A" }), // rule A left out the milk
      frame("TRN-20261123-09", "2026-11-23T09:00:00+07:00", { purpose: "training" }), // never scored
      frame("AUD-20261123-08", "2026-11-23T08:00:00+07:00", { status: "pending" }), // not labelled yet
    ]),
    ["AUD-20261123-17", "AUD-20261123-19", "AUD-20261124-12"]
  );
  assert.deepEqual(relabelQueue([]), []);
});

test("the payload says the missed cans were checked", () => {
  assert.deepEqual(toPayload({ 1: { verdict: "out_of_scope", trueSku: null } }, []), {
    verdicts: [{ box_id: 1, verdict: "out_of_scope" }],
    missed: [],
    misses_checked: true,
  });
});

test("a box that needs a flavour never offers Right", () => {
  assert.equal(nextVerdict(null, true), "wrong_sku");
  assert.equal(nextVerdict("wrong_sku", true), "not_product");
  assert.equal(nextVerdict("not_product", true), "out_of_scope");
  assert.equal(nextVerdict("out_of_scope", true), null);
  assert.equal(nextVerdict(null), "correct");
});

test("the queue opens scoring, then training, then review frames, each oldest first", () => {
  const it = (audit_id: string, purpose: "scoring" | "training" | "review", capture_timestamp: string) => ({
    audit_id,
    purpose,
    capture_timestamp,
  });
  assert.deepEqual(
    labelQueueOrder([
      it("R1", "review", "2026-11-24T10:00:00+07:00"),
      it("T1", "training", "2026-11-25T10:00:00+07:00"),
      it("A2", "scoring", "2026-11-25T09:00:00+07:00"),
      it("A1", "scoring", "2026-11-24T09:00:00+07:00"),
      it("T0", "training", "2026-11-23T10:00:00+07:00"),
    ]),
    ["A1", "A2", "T0", "T1", "R1"]
  );
});

test("comparison frames come after scoring frames and before training frames", () => {
  const it = (audit_id: string, purpose: "scoring" | "training" | "review" | "compare") => ({
    audit_id,
    purpose,
    capture_timestamp: "2026-11-28T10:00:00+07:00",
  });
  assert.deepEqual(labelQueueOrder([it("TRN-1", "training"), it("CMP-1", "compare"), it("REV-1", "review"), it("AUD-1", "scoring")]), [
    "AUD-1",
    "CMP-1",
    "TRN-1",
    "REV-1",
  ]);
});

test("a review frame saves with its pre-filled Right boxes and every ? box decided", () => {
  const boxes = [
    { box_id: 1, sku_id: null },
    { box_id: 2, sku_id: "hot160" },
  ];
  const labels: Record<number, BoxLabel> = {
    1: { verdict: "wrong_sku", trueSku: "original145" },
    2: { verdict: "correct", trueSku: null },
  };
  assert.equal(canSave(boxes, labels, true), true);
  assert.equal(canSave(boxes, { 2: labels[2] }, true), false);
});

// --- faster labelling (plan 2026-11-27-website-optimization-batch3, Task 2) ---
import { markRestCorrect, nextUnjudged, restCount, verdictForKey } from "./audit-labeling.ts";

test("keys 1 to 4 give the four verdicts; a ? box has no Right", () => {
  assert.equal(verdictForKey("1"), "correct");
  assert.equal(verdictForKey("2"), "wrong_sku");
  assert.equal(verdictForKey("3"), "not_product");
  assert.equal(verdictForKey("4"), "out_of_scope");
  assert.equal(verdictForKey("5"), null);
  assert.equal(verdictForKey("Enter"), null);
  assert.equal(verdictForKey("1", true), null);
  assert.equal(verdictForKey("2", true), "wrong_sku");
});

test("marking the rest right leaves judged boxes and ? boxes alone", () => {
  const boxes = [
    { box_id: 1, sku_id: "a" },
    { box_id: 2, sku_id: "a" },
    { box_id: 3, sku_id: null, needs_flavour: true },
    { box_id: 4, sku_id: "b" },
  ];
  const labels: Record<number, BoxLabel> = { 2: { verdict: "wrong_sku", trueSku: "b" } };
  assert.equal(restCount(boxes, labels), 2);
  const marked = markRestCorrect(boxes, labels);
  assert.deepEqual(marked, {
    1: { verdict: "correct", trueSku: null },
    2: { verdict: "wrong_sku", trueSku: "b" },
    4: { verdict: "correct", trueSku: null },
  });
  assert.equal(restCount(boxes, marked), 0);
  assert.equal(canSave(boxes, marked, true), false); // the ? box still needs its flavour
});

test("the next box to judge follows the list and wraps round", () => {
  const boxes = [
    { box_id: 1, sku_id: "a" },
    { box_id: 2, sku_id: "a" },
    { box_id: 3, sku_id: "b" },
  ];
  const labels: Record<number, BoxLabel> = { 2: { verdict: "correct", trueSku: null } };
  assert.equal(nextUnjudged(boxes, labels, null), 1);
  assert.equal(nextUnjudged(boxes, labels, 1), 3);
  assert.equal(nextUnjudged(boxes, labels, 3), 1);
  const all: Record<number, BoxLabel> = {
    ...labels,
    1: { verdict: "correct", trueSku: null },
    3: { verdict: "not_product", trueSku: null },
  };
  assert.equal(nextUnjudged(boxes, all, 1), null);
});

test("the queue follows when a frame entered it, not when its picture was taken", () => {
  const ids = labelQueueOrder([
    {
      audit_id: "TRN-new",
      purpose: "training",
      capture_timestamp: "2026-11-28T10:07:00+07:00",
      queue_at: "2026-11-28T10:59:00+07:00",
    },
    {
      // a frame put in the queue just now whose picture is a week old
      audit_id: "TRN-late",
      purpose: "training",
      capture_timestamp: "2026-11-21T08:07:00+07:00",
      queue_at: "2026-11-28T11:30:00+07:00",
    },
    // an item without queue_at (an older backend): its capture time stands in
    { audit_id: "TRN-old", purpose: "training", capture_timestamp: "2026-11-27T09:07:00+07:00" },
  ]);
  assert.deepEqual(ids, ["TRN-old", "TRN-new", "TRN-late"]);
});

test("frames that arrive while labelling come next, each once, in queue order", () => {
  const item = (audit_id: string, minute: string, purpose: "scoring" | "training" = "training") => ({
    audit_id,
    purpose,
    capture_timestamp: `2026-11-28T10:${minute}:00+07:00`,
    queue_at: `2026-11-28T11:${minute}:00+07:00`,
  });
  const queue = ["A", "B", "C"];
  // the labeller just saved B (index 1). C still waits; D and E arrived meanwhile, E being a scoring frame
  const now = [item("C", "03"), item("D", "09"), item("E", "10", "scoring")];
  assert.deepEqual(withArrivals(queue, 1, now), ["A", "B", "E", "D", "C"]);
  // nothing new: the very same list, so the labeller's place does not move
  assert.equal(withArrivals(queue, 1, [item("C", "03")]), queue);
  // at the end of the list an arrival still gets its turn
  assert.deepEqual(withArrivals(queue, 2, [item("D", "09")]), ["A", "B", "C", "D"]);
});

// --- Blind flavours (spec 2026-11-28-blind-flavour-labels-design): a box shown without the model's name ---

const blind = {
  box_id: 3,
  sku_id: null,
  needs_flavour: true,
  look_alikes: ["cheese145", "hot160", "original145", "sourcream150"],
};

test("a flavour key picks that flavour for a box without a suggestion", () => {
  assert.equal(flavourForKey("q", blind), "cheese145");
  assert.equal(flavourForKey("R", blind), "sourcream150"); // Shift or Caps Lock on
  assert.equal(flavourForKey("t", blind), null); // a fifth key, but only four flavours
  assert.equal(flavourForKey("1", blind), null);
});

test("flavour keys do nothing on a box that has a suggestion", () => {
  assert.equal(flavourForKey("q", { box_id: 2, sku_id: "hot160" }), null);
});

test("the Model column shows only when every box has a suggestion", () => {
  assert.equal(showsModelTotals(twoHot), true);
  assert.equal(showsModelTotals([...twoHot, blind]), false);
});

const GROUPS = [{ look_alikes: ["cheese145", "hot160", "original145", "sourcream150"], name: "Slide — flavour not visible" }];

test("a missed point picks a flavour group or a product, and only named points count for a product", () => {
  const unseen = missedPointFor("group:0", GROUPS, { x: 10.4, y: 20.6 });
  assert.deepEqual(unseen, { sku_id: null, look_alikes: GROUPS[0].look_alikes, x: 10.4, y: 20.6 });
  assert.deepEqual(missedPointFor("hot160", GROUPS, { x: 1, y: 2 }), { sku_id: "hot160", x: 1, y: 2 });
  assert.equal(missedPointFor("", GROUPS, { x: 1, y: 2 }), null);
  assert.deepEqual(totalsBySku([], {}, [unseen!, { sku_id: "hot160", x: 1, y: 2 }]), { hot160: { model: 0, truth: 1 } });
  assert.deepEqual(toPayload({}, [unseen!]).missed, [
    { sku_id: null, look_alikes: GROUPS[0].look_alikes, x: 10, y: 21 },
  ]);
  assert.deepEqual(toPayload({}, [{ sku_id: "hot160", x: 1.2, y: 2.7 }]).missed, [{ sku_id: "hot160", x: 1, y: 3 }]);
});
