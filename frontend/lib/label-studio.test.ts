// Unit tests for one frame's state in the label studio (run: npm test). Expected values are worked out by hand.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  answerForKey,
  answerSpot,
  cancelMark,
  canSave,
  clearDraft,
  goToSpot,
  keepEarlier,
  loadDraft,
  moveSpot,
  nameMark,
  nextStep,
  openFrame,
  placeMark,
  removeMark,
  reopenBox,
  resolveLost,
  saveDraft,
  spotsLeft,
  toSaveBody,
  undo,
} from "./label-studio.ts";
import type { ApiStudioFrame } from "./api.ts";

type Studio = ApiStudioFrame["studio"];

function frameOf(studio: Partial<Studio>, aiBoxes: ApiStudioFrame["ai_boxes"] = []): ApiStudioFrame {
  return {
    audit_id: "AUD-1",
    ai_boxes: aiBoxes,
    verdicts: [],
    missed: [],
    frame_url: "https://signed.example/a",
    products: [],
    studio: { keeping: false, boxes: [], lost: [], marks: [], check: null, day: [], prefill: [], ...studio },
  } as unknown as ApiStudioFrame;
}

const ai = (box_id: number, sku_id: string | null, look_alikes?: string[]) => ({
  box_id,
  sku_id,
  conf: 0.9,
  box: [0, 0, 10, 10] as [number, number, number, number],
  ...(look_alikes ? { look_alikes, needs_flavour: sku_id === null } : {}),
});

// boxes 1, 2, 3 asked; box 4 kept; one lost unit
const mixed = () =>
  frameOf(
    {
      boxes: [
        { box_id: 1, state: "ask", reason: "ask" },
        { box_id: 2, state: "ask", reason: "new" },
        { box_id: 3, state: "ask", reason: "diff" },
        { box_id: 4, state: "kept", answer: "hot160", from_time: "06:20", by: "you" },
      ],
      lost: [{ lost_id: "L1", box: [1, 2, 3, 4], answer: "hot160", from_time: "06:20" }],
    },
    [ai(1, "hot160"), ai(2, null, ["a", "b"]), ai(3, "cheese160"), ai(4, "hot160")]
  );

test("opening a frame makes one spot per asked box and per lost unit, kept boxes make none", () => {
  const s = openFrame(mixed());
  assert.deepEqual(
    s.spots.map((p) => (p.kind === "box" ? `box${p.boxId}:${p.reason}` : `lost:${p.lostId}`)),
    ["box1:ask", "box2:new", "box3:diff", "lost:L1"]
  );
  assert.equal(s.phase, "spots");
  assert.equal(s.active, 0);
  assert.equal(spotsLeft(s), 4);
  assert.equal(s.undo.length, 0);
  const none = openFrame(frameOf({ boxes: [{ box_id: 4, state: "kept", answer: "x", from_time: null, by: "machine" }] }));
  assert.equal(none.phase, "missed");
  assert.equal(none.spots.length, 0);
  assert.equal(none.active, 0);
});

test("opening fills answers from prefill and marks from studio.marks, else from the stored missed", () => {
  const f = frameOf({
    boxes: [
      { box_id: 1, state: "ask", reason: "ask" },
      { box_id: 2, state: "ask", reason: "ask" },
    ],
    prefill: [{ box_id: 1, answer: "hot160" }],
  });
  f.missed = [{ sku_id: "hot160", x: 5, y: 6 }];
  const s = openFrame(f);
  assert.equal(s.active, 1); // first unanswered
  assert.equal(spotsLeft(s), 1);
  assert.deepEqual(
    s.marks.map((m) => [m.sku_id, m.x, m.y, !!m.kept]),
    [["hot160", 5, 6, false]]
  );
  f.studio.marks = [{ sku_id: "cheese160", x: 1, y: 2, kept: true, from_time: "06:20" }];
  assert.deepEqual(
    openFrame(f).marks.map((m) => [m.sku_id, !!m.kept]),
    [["cheese160", true]]
  );
});

test("an answer moves to the next unanswered spot and then to the missed step", () => {
  let s = openFrame(mixed());
  s = answerSpot(s, "hot160");
  assert.equal(s.active, 1);
  s = answerSpot(s, "not_ours");
  assert.equal(s.active, 2);
  s = answerSpot(s, "cant_tell");
  assert.equal(s.active, 3); // the lost spot
  assert.equal(s.phase, "spots");
  s = resolveLost(s, "gone");
  assert.equal(s.phase, "missed");
  assert.equal(spotsLeft(s), 0);
  // wrapping: answer the last spot first, the next unanswered one is the first
  let w = openFrame(mixed());
  w = moveSpot(moveSpot(moveSpot(w, 1), 1), 1);
  assert.equal(w.active, 3);
  w = resolveLost(w, "still");
  assert.equal(w.active, 0);
  assert.equal(w.phase, "spots");
});

test("nextStep goes to the missed step only when every spot is answered", () => {
  const s = openFrame(mixed());
  assert.equal(nextStep(s).phase, "spots");
  let done = answerSpot(answerSpot(answerSpot(s, "a"), "b"), "c");
  done = { ...resolveLost(done, "gone"), phase: "spots" };
  assert.equal(nextStep(done).phase, "missed");
});

test("a check remembers the first answer and whether it matched", () => {
  const f = frameOf({
    check: 7,
    boxes: [{ box_id: 7, state: "ask", reason: "check", earlier: { answer: "hot160", from_time: "06:20" } }],
  });
  let s = openFrame(f);
  assert.deepEqual(s.check, { boxId: 7, first: null, same: null, earlier: "hot160" });
  s = answerSpot(s, "cheese160");
  assert.deepEqual([s.check?.first, s.check?.same], ["cheese160", false]);
  s = answerSpot(reopenBox(s, 7), "hot160"); // a second answer does not change the record
  assert.deepEqual([s.check?.first, s.check?.same], ["cheese160", false]);
  const matched = answerSpot(openFrame(f), "hot160");
  assert.deepEqual([matched.check?.first, matched.check?.same], ["hot160", true]);
});

test("keepEarlier puts the earlier answer back", () => {
  const f = frameOf({
    check: 7,
    boxes: [
      { box_id: 7, state: "ask", reason: "check", earlier: { answer: "hot160", from_time: "06:20" } },
      { box_id: 8, state: "ask", reason: "ask" },
    ],
  });
  let s = answerSpot(openFrame(f), "cheese160");
  s = keepEarlier(s, f);
  const spot = s.spots[0];
  assert.equal(spot.kind === "box" && spot.answer, "hot160");
  assert.equal(s.check?.first, "cheese160"); // what the person first said stays on record
  // without a check, nothing changes
  const plain = openFrame(mixed());
  assert.deepEqual(keepEarlier(plain, mixed()), plain);
});

test('a lost spot answered "other" needs a product', () => {
  let s = openFrame(frameOf({ lost: [{ lost_id: "L1", box: [1, 2, 3, 4], answer: "hot160", from_time: "06:20" }] }));
  s = resolveLost(s, "other");
  assert.equal(spotsLeft(s), 1);
  assert.equal(s.phase, "spots");
  s = answerSpot(s, "cant_tell"); // not a product
  assert.equal(spotsLeft(s), 1);
  s = answerSpot(s, "cheese160");
  assert.equal(spotsLeft(s), 0);
  assert.equal(s.phase, "missed");
  assert.deepEqual(toSaveBody(s).lost, [{ lost_id: "L1", result: "other", answer: "cheese160" }]);
  // changing the result drops the product
  const again = resolveLost({ ...s, phase: "spots", active: 0 }, "still");
  assert.deepEqual(toSaveBody(again).lost, [{ lost_id: "L1", result: "still" }]);
});

test("undo walks back one action at a time", () => {
  const s0 = openFrame(mixed());
  const s1 = answerSpot(s0, "hot160");
  const s2 = answerSpot(s1, "not_ours");
  assert.deepEqual({ ...undo(s2), undo: [] }, { ...s1, undo: [] });
  assert.deepEqual({ ...undo(undo(s2)), undo: [] }, { ...s0, undo: [] });
  assert.equal(undo(undo(undo(s2))).undo.length, 0);
  assert.deepEqual(undo(s0), s0); // empty list: the same state
  let big = { ...openFrame(frameOf({})), phase: "missed" as const };
  for (let i = 0; i < 100; i++) big = placeMark(big, i, i);
  assert.equal(big.undo.length, 80);
});

test("marks are placed in the missed step, named, and removed", () => {
  let s = openFrame(frameOf({}));
  assert.equal(s.phase, "missed");
  assert.equal(canSave(s), true);
  s = placeMark(s, 10.4, 20.6);
  assert.deepEqual(s.pending, { x: 10.4, y: 20.6 });
  assert.equal(canSave(s), false);
  s = nameMark(s, "hot160");
  assert.equal(s.pending, null);
  s = placeMark(s, 1, 2);
  s = nameMark(s, null, ["a", "b"]);
  assert.deepEqual(s.marks[1], { sku_id: null, look_alikes: ["a", "b"], x: 1, y: 2 });
  assert.equal(nameMark(s, "hot160"), s); // nothing pending
  s = removeMark(s, 0);
  assert.equal(s.marks.length, 1);
  // not in the spots step
  const spots = openFrame(mixed());
  assert.equal(placeMark(spots, 1, 1).pending, null);
  assert.equal(canSave(spots), false);
});

test("reopening a spot makes it active; reopening a kept box appends a spot", () => {
  let s = answerSpot(openFrame(mixed()), "hot160");
  const same = reopenBox(s, 1);
  assert.equal(same.active, 0);
  assert.equal(same.spots.length, 4);
  assert.equal(spotsLeft(same), spotsLeft(s));
  s = { ...s, phase: "missed" };
  const kept = reopenBox(s, 4);
  assert.equal(kept.phase, "spots");
  assert.equal(kept.spots.length, 5);
  assert.deepEqual(kept.spots[4], { kind: "box", boxId: 4, reason: "again", answer: null });
  assert.equal(kept.active, 4);
});

test("going to a spot shows the spots step on it, also from the missed step, without an undo step", () => {
  let s = openFrame(mixed());
  s = answerSpot(answerSpot(answerSpot(s, "hot160"), "not_ours"), "cheese160");
  s = resolveLost(s, "gone");
  assert.equal(s.phase, "missed");
  const back = goToSpot(s, 3); // the lost spot
  assert.equal(back.phase, "spots");
  assert.equal(back.active, 3);
  assert.equal(back.undo.length, s.undo.length);
  assert.equal(spotsLeft(back), 0);
  assert.equal(goToSpot(s, 4), s); // no such spot
  assert.equal(goToSpot(s, -1), s);
  const none = openFrame(frameOf({}));
  assert.equal(goToSpot(none, 0), none);
});

test("cancelling a pending mark drops the point and is one undo step", () => {
  let s = openFrame(frameOf({}));
  assert.equal(cancelMark(s), s); // nothing pending
  s = placeMark(s, 5, 6);
  const cancelled = cancelMark(s);
  assert.equal(cancelled.pending, null);
  assert.equal(canSave(cancelled), true);
  assert.equal(cancelled.undo.length, s.undo.length + 1);
  assert.deepEqual(undo(cancelled).pending, { x: 5, y: 6 });
});

test("the save body holds only what the person did", () => {
  const f = mixed();
  f.studio.marks = [{ sku_id: "hot160", x: 10.4, y: 20.6, kept: true, from_time: "06:20" }];
  let s = openFrame(f);
  s = answerSpot(s, "hot160");
  s = answerSpot(s, "not_ours");
  s = answerSpot(s, "cheese160");
  s = resolveLost(s, "gone");
  s = reopenBox(s, 4);
  s = answerSpot(s, "cheese160");
  s = placeMark(s, 30.2, 40.7);
  s = nameMark(s, null, ["a", "b"]);
  assert.deepEqual(toSaveBody(s), {
    answers: [
      { box_id: 1, answer: "hot160" },
      { box_id: 2, answer: "not_ours" },
      { box_id: 3, answer: "cheese160" },
      { box_id: 4, answer: "cheese160" },
    ],
    lost: [{ lost_id: "L1", result: "gone" }],
    missed: [
      { sku_id: "hot160", x: 10, y: 21 },
      { sku_id: null, look_alikes: ["a", "b"], x: 30, y: 41 },
    ],
    check: null,
  });
  // kept boxes the person never reopened never appear
  assert.ok(!toSaveBody(openFrame(f)).answers.some((a) => a.box_id === 4));
  const c = frameOf({
    check: 7,
    boxes: [{ box_id: 7, state: "ask", reason: "check", earlier: { answer: "x", from_time: "06:20" } }],
  });
  assert.deepEqual(toSaveBody(answerSpot(openFrame(c), "y")).check, { box_id: 7, first: "y" });
  assert.equal(toSaveBody(openFrame(c)).check, null);
});

test("functions never change their argument", () => {
  const f = mixed();
  const copy = JSON.stringify(openFrame(f));
  const frozen = JSON.parse(copy);
  const deepFreeze = (o: unknown): void => {
    if (o && typeof o === "object") {
      Object.freeze(o);
      Object.values(o).forEach(deepFreeze);
    }
  };
  deepFreeze(frozen);
  deepFreeze(f);
  let t = answerSpot(frozen, "hot160");
  t = resolveLost(moveSpot(t, 1), "still");
  t = reopenBox(t, 4);
  t = placeMark({ ...t, phase: "missed" }, 1, 1);
  t = nameMark(t, "hot160");
  t = removeMark(t, 0);
  undo(t);
  assert.equal(JSON.stringify(frozen), copy);
});

test("keys", () => {
  const f = frameOf({}, [ai(1, "hot160"), ai(2, null, ["a", "b", "c", "d", "e"])]);
  const named = { kind: "box", boxId: 1, reason: "ask", answer: null } as const;
  const nameless = { kind: "box", boxId: 2, reason: "ask", answer: null } as const;
  const lost = { kind: "lost", lostId: "L1", box: [0, 0, 1, 1], result: null, answer: null } as const;
  const table: [string, typeof named | typeof nameless | typeof lost, string | null][] = [
    ["1", named, "hot160"],
    ["3", named, "not_ours"],
    ["4", named, "cant_tell"],
    ["2", named, null],
    ["q", named, null],
    ["1", nameless, null],
    ["3", nameless, "not_ours"],
    ["4", nameless, "cant_tell"],
    ["q", nameless, "a"],
    ["W", nameless, "b"],
    ["t", nameless, "e"],
    ["y", nameless, null], // only five look-alikes
    ["z", nameless, null],
    ["1", lost, "still"],
    ["2", lost, "gone"],
    ["3", lost, "other"],
    ["4", lost, null],
    ["q", lost, null],
  ];
  for (const [key, spot, want] of table) assert.equal(answerForKey(key, spot, f), want, `${key} on ${spot.kind}`);
  // a spot whose box the frame does not know answers only the fixed keys
  assert.equal(answerForKey("1", { kind: "box", boxId: 99, reason: "ask", answer: null }, f), null);
  assert.equal(answerForKey("3", { kind: "box", boxId: 99, reason: "ask", answer: null }, f), "not_ours");
});

class Store {
  data = new Map<string, string>();
  setItem(k: string, v: string) {
    this.data.set(k, v);
  }
  getItem(k: string) {
    return this.data.get(k) ?? null;
  }
  removeItem(k: string) {
    this.data.delete(k);
  }
}

test("a draft is removed after the frame is saved, and only that frame's", () => {
  const store = new Store();
  saveDraft(store, "AUD-1", openFrame(mixed()));
  saveDraft(store, "AUD-2", openFrame(mixed()));
  clearDraft(store, "AUD-1");
  assert.equal(loadDraft(store, "AUD-1", mixed()), null);
  assert.ok(loadDraft(store, "AUD-2", mixed()));
  clearDraft(store, "AUD-9"); // none there: nothing happens
  clearDraft({ removeItem: () => { throw new Error("blocked"); } }, "AUD-2"); // storage blocked: no throw
});

test("a draft comes back for the same frame and is dropped when the frame's boxes changed", () => {
  const f = mixed();
  const store = new Store();
  assert.equal(loadDraft(store, "AUD-1", f), null);
  let s = answerSpot(openFrame(f), "hot160");
  s = reopenBox(s, 4); // an "again" spot does not count for the match
  saveDraft(store, "AUD-1", s);
  const stored = store.data.get("label-studio:draft:v1:AUD-1");
  assert.ok(stored);
  assert.deepEqual(JSON.parse(stored).undo, []);
  const back = loadDraft(store, "AUD-1", { ...mixed(), frame_url: "https://signed.example/other" });
  assert.deepEqual(back, { ...s, undo: [] });
  // another box asked: dropped
  const changed = mixed();
  changed.studio.boxes.push({ box_id: 9, state: "ask", reason: "ask" });
  assert.equal(loadDraft(store, "AUD-1", changed), null);
  // another lost unit: dropped
  const lostChanged = mixed();
  lostChanged.studio.lost = [];
  assert.equal(loadDraft(store, "AUD-1", lostChanged), null);
  // not JSON, or another shape: dropped
  store.setItem("label-studio:draft:v1:AUD-2", "{nope");
  assert.equal(loadDraft(store, "AUD-2", f), null);
  store.setItem("label-studio:draft:v1:AUD-3", JSON.stringify({ spots: 3 }));
  assert.equal(loadDraft(store, "AUD-3", f), null);
});
