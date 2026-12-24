// Unit tests for one frame's state in the label studio (run: npm test). Expected values are worked out by hand.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  afterConflict,
  afterSave,
  answerForKey,
  answerSpot,
  cancelMark,
  canSave,
  clearDraft,
  CLOSED_WITH_YOUR_WORK,
  conflictNote,
  dayMarkOpens,
  draftHeldWork,
  FINISHED_MEANWHILE,
  FRAME_CHANGED_NOTE,
  finishedInDay,
  goToSpot,
  keepEarlier,
  leftInDay,
  legendEntries,
  loadDraft,
  ownDrafts,
  lookBackNote,
  lostWasText,
  moveSpot,
  nameMark,
  nextInList,
  nextStep,
  NOT_SAVED_CHANGED,
  openFrame,
  passedOver,
  placeMark,
  removeMark,
  reopenBox,
  resolveLost,
  saveDraft,
  spotsLeft,
  toSaveBody,
  undo,
  walkOn,
  type FrameState,
} from "./label-studio.ts";
import type { ApiStudioFrame } from "./api-types.ts";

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
  s = answerSpot(reopenBox(s, 7, f), "hot160"); // a second answer does not change the record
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
  const f = mixed();
  let s = answerSpot(openFrame(f), "hot160");
  const same = reopenBox(s, 1, f);
  assert.equal(same.active, 0);
  assert.equal(same.spots.length, 4);
  assert.equal(spotsLeft(same), spotsLeft(s));
  s = { ...s, phase: "missed" };
  const kept = reopenBox(s, 4, f);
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
  s = reopenBox(s, 4, f);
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
  t = reopenBox(t, 4, f);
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
  const f = mixed(); // no status: not a waiting frame, so a draft made for other boxes is not its own
  const store = new Store();
  assert.equal(loadDraft(store, "AUD-1", f), null);
  let s = answerSpot(openFrame(f), "hot160");
  s = reopenBox(s, 4, f); // an "again" spot does not count for the match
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

test("a draft survives a reload and a new picture link", () => {
  const store = new Store();
  const s = answerSpot(answerSpot(openFrame(mixed()), "hot160"), "not_ours");
  saveDraft(store, "AUD-1", s);
  // after a reload the frame is another object, and its picture link is signed again
  const reloaded = mixed();
  reloaded.frame_url = "https://signed.example/fresh";
  const back = loadDraft(store, "AUD-1", reloaded);
  assert.ok(back);
  assert.deepEqual(
    back.spots.map((p) => (p.kind === "box" ? p.answer : p.result)),
    ["hot160", "not_ours", null, null]
  );
  assert.equal(back.active, 2);
  assert.equal(back.active, s.active);
  assert.equal(back.phase, "spots");
});

test("a draft that would leave the frame unusable is dropped; a missing pending or check becomes null", () => {
  const f = mixed();
  const good = answerSpot(openFrame(f), "hot160");
  const store = new Store();
  const put = (draft: Record<string, unknown>) => store.setItem("label-studio:draft:v1:AUD-1", JSON.stringify(draft));
  const load = () => loadDraft(store, "AUD-1", f);
  const base = { ...good, undo: [] } as Record<string, unknown>;
  put({ ...base, phase: "saved" });
  assert.equal(load(), null);
  for (const active of [-1, 4, 1.5, "1", null]) {
    put({ ...base, active });
    assert.equal(load(), null, `active ${JSON.stringify(active)}`);
  }
  for (const pending of ["x", 3, { x: 1 }, { x: "1", y: 2 }, [1, 2]]) {
    put({ ...base, pending });
    assert.equal(load(), null, `pending ${JSON.stringify(pending)}`);
  }
  put({ ...base, pending: { x: 1, y: 2 } });
  assert.deepEqual(load()?.pending, { x: 1, y: 2 });
  // a draft written without these fields: Save must not stay blocked by an undefined pending
  const bare = { ...base };
  delete bare.pending;
  delete bare.check;
  put(bare);
  const back = load();
  assert.ok(back);
  assert.equal(back.pending, null);
  assert.equal(back.check, null);
  // a box spot the frame does not have, or a spot of no known kind
  put({ ...base, spots: [...good.spots, { kind: "box", boxId: 99, reason: "again", answer: null }] });
  assert.equal(load(), null);
  put({ ...base, spots: [...good.spots, { kind: "odd" }] });
  assert.equal(load(), null);
  // an empty frame: active 0 is the only place
  const empty = frameOf({});
  saveDraft(store, "AUD-2", { ...openFrame(empty), active: 1 });
  assert.equal(loadDraft(store, "AUD-2", empty), null);
  saveDraft(store, "AUD-2", openFrame(empty));
  assert.ok(loadDraft(store, "AUD-2", empty));
});

test("a draft whose check is not the server's check is dropped", () => {
  const f = frameOf({
    check: 7,
    boxes: [
      { box_id: 7, state: "ask", reason: "check", earlier: { answer: "hot160", from_time: "06:20" } },
      { box_id: 8, state: "ask", reason: "ask" },
    ],
  });
  const store = new Store();
  const s = answerSpot(openFrame(f), "cheese160");
  saveDraft(store, "AUD-1", s);
  assert.deepEqual(loadDraft(store, "AUD-1", f)?.check, { boxId: 7, first: "cheese160", same: false, earlier: "hot160" });
  // the server now asks box 8 as the check, or box 7 with another earlier answer, or no check at all
  const other = frameOf({
    check: 8,
    boxes: [
      { box_id: 7, state: "ask", reason: "ask" },
      { box_id: 8, state: "ask", reason: "check", earlier: { answer: "hot160", from_time: "06:20" } },
    ],
  });
  assert.equal(loadDraft(store, "AUD-1", other), null);
  const earlier = frameOf({
    check: 7,
    boxes: [
      { box_id: 7, state: "ask", reason: "check", earlier: { answer: "cheese160", from_time: "06:20" } },
      { box_id: 8, state: "ask", reason: "ask" },
    ],
  });
  assert.equal(loadDraft(store, "AUD-1", earlier), null);
  const none = frameOf({
    boxes: [
      { box_id: 7, state: "ask", reason: "ask" },
      { box_id: 8, state: "ask", reason: "ask" },
    ],
  });
  assert.equal(loadDraft(store, "AUD-1", none), null);
  // a draft made without a check, while the server asks one
  saveDraft(store, "AUD-2", answerSpot(openFrame(none), "x"));
  assert.equal(loadDraft(store, "AUD-2", f), null);
});

test("keepEarlier does nothing until the check has its first answer", () => {
  const f = frameOf({
    check: 7,
    boxes: [
      { box_id: 8, state: "ask", reason: "ask" },
      { box_id: 7, state: "ask", reason: "check", earlier: { answer: "hot160", from_time: "06:20" } },
    ],
  });
  const opened = openFrame(f);
  assert.equal(keepEarlier(opened, f), opened);
  const onCheck = answerSpot(opened, "cheese160"); // box 8 answered, the check box is active and still unanswered
  assert.equal(onCheck.active, 1);
  assert.equal(keepEarlier(onCheck, f), onCheck);
  const answered = answerSpot(onCheck, "cheese160");
  const spot = keepEarlier(answered, f).spots[1];
  assert.equal(spot.kind === "box" && spot.answer, "hot160");
});

test("jumping back to a spot cancels a pending mark, and undo brings it back", () => {
  const f = mixed();
  let s = openFrame(f);
  s = answerSpot(answerSpot(answerSpot(s, "hot160"), "not_ours"), "cheese160");
  s = placeMark(resolveLost(s, "gone"), 5, 6);
  assert.deepEqual(s.pending, { x: 5, y: 6 });
  const back = goToSpot(s, 1);
  assert.deepEqual([back.phase, back.active, back.pending], ["spots", 1, null]);
  assert.equal(back.undo.length, s.undo.length + 1);
  assert.deepEqual([undo(back).phase, undo(back).pending], ["missed", { x: 5, y: 6 }]);
  const asked = reopenBox(s, 2, f); // a box already asked
  assert.deepEqual([asked.phase, asked.active, asked.pending], ["spots", 1, null]);
  const kept = reopenBox(s, 4, f); // a kept box
  assert.deepEqual([kept.phase, kept.active, kept.pending], ["spots", 4, null]);
  assert.deepEqual(undo(kept).pending, { x: 5, y: 6 });
  // with nothing pending, going to a spot stays navigation only
  const plain = resolveLost(answerSpot(answerSpot(answerSpot(openFrame(f), "a"), "b"), "c"), "gone");
  assert.equal(goToSpot(plain, 1).undo.length, plain.undo.length);
});

test("the walk to the next frame passes over frames closed, saved or skipped in this session", () => {
  const ids = ["A", "B", "C", "D"];
  assert.equal(nextInList(ids, 0, new Set()), 1);
  assert.equal(nextInList(ids, 0, new Set(["B", "C"])), 3);
  assert.equal(nextInList(ids, 1, new Set(["A", "C"])), 3); // only forward
  assert.equal(nextInList(ids, 0, new Set(["B", "C", "D"])), null);
  assert.equal(nextInList(ids, 3, new Set()), null); // the last one
  assert.equal(nextInList(ids, -1, new Set(["A"])), 1); // the cursor is before the list
  assert.equal(nextInList([], 0, new Set()), null);
});

test("reopening a box the frame does not have changes nothing", () => {
  const f = mixed();
  const s = answerSpot(openFrame(f), "hot160");
  assert.equal(reopenBox(s, 99, f), s);
  assert.equal(reopenBox({ ...s, phase: "missed" }, 99, f).phase, "missed");
});

// --- a waiting frame whose plan changed while the person worked (a 409 PLAN_CHANGED, or coming back from a look back)

/** mixed(), waiting, with a kept mark: boxes 1, 2, 3 asked, box 4 kept, lost unit L1. */
const waiting = () => {
  const f = mixed();
  f.status = "pending";
  f.studio.marks = [{ sku_id: "hot160", x: 50, y: 60, kept: true, from_time: "06:20" }];
  return f;
};

test("after a plan change the draft keeps the answers whose boxes are still asked", () => {
  const store = new Store();
  let s = openFrame(waiting());
  s = answerSpot(s, "hot160"); // box 1
  s = answerSpot(s, "not_ours"); // box 2
  s = answerSpot(s, "cheese160"); // box 3
  s = resolveLost(s, "gone"); // L1
  s = nameMark(placeMark(s, 70, 80), "cheese160"); // the person's own mark
  assert.equal(s.phase, "missed");
  saveDraft(store, "AUD-1", s);
  // now box 2 is kept, box 4 asked as new, L1 still asked, L2 new; the kept mark moved
  const changed = waiting();
  changed.studio.boxes = [
    { box_id: 1, state: "ask", reason: "ask" },
    { box_id: 2, state: "kept", answer: "hot160", from_time: "07:20", by: "you" },
    { box_id: 3, state: "ask", reason: "diff" },
    { box_id: 4, state: "ask", reason: "new" },
  ];
  changed.studio.lost = [
    { lost_id: "L1", box: [1, 2, 3, 4], answer: "hot160", from_time: "06:20" },
    { lost_id: "L2", box: [5, 6, 7, 8], answer: "cheese160", from_time: "07:20" },
  ];
  changed.studio.marks = [{ sku_id: "hot160", x: 51, y: 61, kept: true, from_time: "07:20" }];
  const back = loadDraft(store, "AUD-1", changed);
  assert.ok(back);
  // box 2's answer (not ours) differs from what the server now keeps (hot160): it stays, answered again (R32)
  assert.deepEqual(
    back.spots.map((p) => (p.kind === "box" ? `box${p.boxId}:${p.reason}:${p.answer}` : `lost:${p.lostId}:${p.result}`)),
    ["box1:ask:hot160", "box3:diff:cheese160", "box4:new:null", "lost:L1:gone", "lost:L2:null", "box2:again:not_ours"]
  );
  assert.deepEqual([back.phase, back.active, back.pending, back.check, back.undo], ["spots", 2, null, null, []]);
  // the server's kept marks now, then the person's own
  assert.deepEqual(
    back.marks.map((m) => [m.sku_id, m.x, m.y, !!m.kept]),
    [
      ["hot160", 51, 61, true],
      ["cheese160", 70, 80, false],
    ]
  );
  // L2 and box 4 wait for an answer; box 2 is sent as the person's answer
  assert.equal(spotsLeft(back), 2);
  assert.ok(toSaveBody(back).answers.some((a) => a.box_id === 2 && a.answer === "not_ours"));
});

test("after a plan change an answer to a box the server now keeps is answered again when it differs, dropped when it is the kept answer", () => {
  const store = new Store();
  let s = openFrame(waiting());
  s = answerSpot(s, "hot160"); // box 1
  s = answerSpot(s, "hot160"); // box 2
  s = answerSpot(s, "cheese160"); // box 3
  s = resolveLost(s, "gone"); // L1
  saveDraft(store, "AUD-1", s);
  const changed = waiting();
  changed.studio.boxes = [
    { box_id: 1, state: "ask", reason: "ask" },
    { box_id: 2, state: "kept", answer: "hot160", from_time: "07:20", by: "you" }, // the person's answer: dropped
    { box_id: 3, state: "kept", answer: "hot160", from_time: "07:20", by: "you" }, // cheese160 differs: answered again
    { box_id: 4, state: "kept", answer: "hot160", from_time: "06:20", by: "you" },
  ];
  const back = loadDraft(store, "AUD-1", changed);
  assert.ok(back);
  assert.deepEqual(
    back.spots.map((p) => (p.kind === "box" ? `box${p.boxId}:${p.reason}:${p.answer}` : `lost:${p.lostId}:${p.result}`)),
    ["box1:ask:hot160", "lost:L1:gone", "box3:again:cheese160"]
  );
  assert.equal(spotsLeft(back), 0);
  assert.deepEqual(toSaveBody(back).answers, [
    { box_id: 1, answer: "hot160" },
    { box_id: 3, answer: "cheese160" },
  ]);
});

// --- kept marks in a draft: the server's as they are now, less those the person removed (by place), and their own --

test("a draft takes the kept marks as the server keeps them now: a corrected product follows, the asked spots unchanged", () => {
  const store = new Store();
  let s = answerSpot(openFrame(waiting()), "hot160");
  s = { ...s, phase: "missed" as const };
  s = nameMark(placeMark(s, 70, 80), "cheese160");
  saveDraft(store, "AUD-1", s);
  // a source answer was corrected meanwhile: the kept mark at (50, 60) now says cheese160
  const corrected = waiting();
  corrected.studio.marks = [{ sku_id: "cheese160", x: 50, y: 60, kept: true, from_time: "06:20" }];
  const back = loadDraft(store, "AUD-1", corrected);
  assert.ok(back);
  assert.deepEqual(
    back.marks.map((m) => [m.sku_id, m.x, m.y, !!m.kept]),
    [
      ["cheese160", 50, 60, true],
      ["cheese160", 70, 80, false],
    ]
  );
  assert.deepEqual(toSaveBody(back).missed, [
    { sku_id: "cheese160", x: 50, y: 60 },
    { sku_id: "cheese160", x: 70, y: 80 },
  ]);
  assert.deepEqual(back.spots, s.spots); // the rest of the draft as it was
});

test("removing a kept mark remembers its place; removing the person's own mark does not; undo brings it back", () => {
  let s = { ...openFrame(waiting()), phase: "missed" as const };
  assert.deepEqual(s.removed, []);
  s = nameMark(placeMark(s, 70, 80), "cheese160");
  const own = removeMark(s, 1);
  assert.deepEqual(own.removed, []);
  const gone = removeMark(s, 0);
  assert.deepEqual(gone.removed, [{ x: 50, y: 60 }]);
  assert.deepEqual(gone.marks.map((m) => m.x), [70]);
  assert.deepEqual(undo(gone).removed, []);
  assert.equal(undo(gone).marks.length, 2);
});

test("a kept mark the person removed stays removed when the server offers a kept mark at the same place, whatever its product", () => {
  const store = new Store();
  const s = removeMark({ ...answerSpot(openFrame(waiting()), "hot160"), phase: "missed" as const }, 0);
  saveDraft(store, "AUD-1", s);
  const offer = (f: ApiStudioFrame) => {
    f.studio.marks = [
      { sku_id: "cheese160", x: 50, y: 60, kept: true, from_time: "06:20" }, // the removed place, another product
      { sku_id: "hot160", x: 90, y: 95, kept: true, from_time: "07:20" }, // a place the person never saw a mark at
    ];
    return f;
  };
  // the asked spots unchanged
  const own = loadDraft(store, "AUD-1", offer(waiting()));
  assert.ok(own);
  assert.deepEqual(own.marks.map((m) => [m.sku_id, m.x, m.y]), [["hot160", 90, 95]]);
  assert.deepEqual(own.removed, [{ x: 50, y: 60 }]);
  // a plan change (409): the same
  const changed = offer(waiting());
  changed.studio.lost = [];
  const merged = loadDraft(store, "AUD-1", changed);
  assert.ok(merged);
  assert.deepEqual(merged.marks.map((m) => [m.sku_id, m.x, m.y]), [["hot160", 90, 95]]);
  assert.deepEqual(merged.removed, [{ x: 50, y: 60 }]);
  assert.deepEqual(toSaveBody(merged).missed, [{ sku_id: "hot160", x: 90, y: 95 }]);
});

test("a draft written before removed kept marks were remembered still loads", () => {
  const store = new Store();
  const s = answerSpot(openFrame(waiting()), "hot160");
  const old = { ...s, undo: [] } as Record<string, unknown>;
  delete old.removed;
  store.setItem("label-studio:draft:v1:AUD-1", JSON.stringify(old));
  const back = loadDraft(store, "AUD-1", waiting());
  assert.ok(back);
  assert.deepEqual(back.removed, []);
  assert.deepEqual(back.marks.map((m) => [m.sku_id, m.x, m.y, !!m.kept]), [["hot160", 50, 60, true]]);
  // a removed list that is not a list of places makes the draft unusable
  store.setItem("label-studio:draft:v1:AUD-1", JSON.stringify({ ...old, removed: [{ x: "50" }] }));
  assert.equal(loadDraft(store, "AUD-1", waiting()), null);
});

// --- where the walk goes ------------------------------------------------------------------------------------------

test("the walk goes to the frame the server names, else the next of the list; at the end it closes, or stays on a message", () => {
  const ids = ["A", "B", "C"];
  const none = new Set<string>();
  assert.deepEqual(walkOn(ids, 0, none, "C"), { to: "frame", id: "C", at: 2, message: null });
  assert.deepEqual(walkOn(ids, 0, none, "X"), { to: "frame", id: "X", at: -1, message: null }); // not in the list
  assert.deepEqual(walkOn(ids, 0, new Set(["B"]), null), { to: "frame", id: "C", at: 2, message: null });
  assert.deepEqual(walkOn(ids, 2, none, null), { to: "close" });
  assert.deepEqual(walkOn(ids, 2, none, null, null), { to: "close" });
  // a note about the frame just left (it was finished meanwhile): read on the next frame, or, with none left, the
  // studio stays open on its ending words instead of closing
  const note = { on: "… so the studio went on …", end: "… it was the last frame …" };
  assert.deepEqual(walkOn(ids, 1, none, null, note), { to: "frame", id: "C", at: 2, message: note.on });
  assert.deepEqual(walkOn(ids, 2, none, null, note), { to: "stay", message: note.end });
  // the words: a refused save says so; neither ending sends the person to a day strip they no longer have
  assert.match(FINISHED_MEANWHILE.conflict.on, /^Not saved: /);
  assert.match(FINISHED_MEANWHILE.conflict.end, /^Not saved: /);
  for (const why of ["conflict", "return"] as const) {
    assert.match(FINISHED_MEANWHILE[why].on, /day strip/);
    assert.doesNotMatch(FINISHED_MEANWHILE[why].end, /day strip|went on/);
  }
});

test("after a plan change that only dropped a question, a draft at the missed step stays there", () => {
  const store = new Store();
  let s = openFrame(waiting());
  s = resolveLost(answerSpot(answerSpot(answerSpot(s, "hot160"), "not_ours"), "cheese160"), "still");
  saveDraft(store, "AUD-1", s);
  const fewer = waiting();
  fewer.studio.lost = [];
  const back = loadDraft(store, "AUD-1", fewer);
  assert.ok(back);
  assert.equal(spotsLeft(back), 0);
  assert.equal(back.phase, "missed");
  assert.equal(canSave(back), true);
  assert.deepEqual(toSaveBody(back).lost, []);
  // a draft still in the spots step stays in it
  saveDraft(store, "AUD-2", { ...s, phase: "spots", active: 0 });
  assert.deepEqual([loadDraft(store, "AUD-2", fewer)?.phase, loadDraft(store, "AUD-2", fewer)?.active], ["spots", 0]);
});

test("after a plan change a new check is asked fresh; the same check keeps its first answer", () => {
  const plan = (check: number, earlier: string) => {
    const f = frameOf({
      check,
      boxes: [
        check === 7
          ? { box_id: 7, state: "ask", reason: "check", earlier: { answer: earlier, from_time: "06:20" } }
          : { box_id: 7, state: "ask", reason: "ask" },
        check === 8
          ? { box_id: 8, state: "ask", reason: "check", earlier: { answer: earlier, from_time: "06:20" } }
          : { box_id: 8, state: "ask", reason: "ask" },
        { box_id: 9, state: "ask", reason: "new" },
      ],
    });
    f.status = "pending";
    return f;
  };
  const store = new Store();
  const s = answerSpot(answerSpot(openFrame(plan(7, "hot160")), "cheese160"), "cheese160"); // box 7 (the check), box 8
  saveDraft(store, "AUD-1", s);
  // the check moved to box 8: box 7 keeps its answer as a plain one, box 8 is asked fresh, the old record goes
  const moved = loadDraft(store, "AUD-1", plan(8, "hot160"));
  assert.ok(moved);
  assert.deepEqual(
    moved.spots.map((p) => p.kind === "box" && p.answer),
    ["cheese160", null, null]
  );
  assert.deepEqual(moved.check, { boxId: 8, first: null, same: null, earlier: "hot160" });
  // the same check, another box added: the check keeps its first answer and box 7 its answer
  const same = plan(7, "hot160");
  same.studio.boxes.push({ box_id: 10, state: "ask", reason: "new" });
  const kept = loadDraft(store, "AUD-1", same);
  assert.ok(kept);
  assert.deepEqual(kept.check, { boxId: 7, first: "cheese160", same: false, earlier: "hot160" });
  assert.deepEqual(
    kept.spots.map((p) => p.kind === "box" && p.answer),
    ["cheese160", "cheese160", null, null]
  );
  // the earlier answer of the check changed: a new check
  assert.deepEqual(loadDraft(store, "AUD-1", plan(7, "cheese160"))?.check, {
    boxId: 7,
    first: null,
    same: null,
    earlier: "cheese160",
  });
});

test("after a plan change a kept box answered again stays answered again while the server keeps it", () => {
  const store = new Store();
  const f = waiting();
  let s = reopenBox(openFrame(f), 4, f); // box 4 is kept: answer it again
  s = answerSpot(s, "cheese160");
  saveDraft(store, "AUD-1", s);
  const changed = waiting();
  changed.studio.lost = [];
  const back = loadDraft(store, "AUD-1", changed);
  assert.ok(back);
  assert.deepEqual(back.spots.at(-1), { kind: "box", boxId: 4, reason: "again", answer: "cheese160" });
  // once the server asks box 4 itself, the answer goes to its own spot and no "again" spot is left
  const asked = waiting();
  asked.studio.boxes[3] = { box_id: 4, state: "ask", reason: "diff" };
  asked.studio.lost = [];
  const own = loadDraft(store, "AUD-1", asked);
  assert.ok(own);
  assert.deepEqual(
    own.spots.map((p) => (p.kind === "box" ? `${p.boxId}:${p.reason}:${p.answer}` : p.lostId)),
    ["1:ask:null", "2:new:null", "3:diff:null", "4:diff:cheese160"]
  );
});

test("a finished frame's draft comes back only when it is its own", () => {
  const store = new Store();
  saveDraft(store, "AUD-1", answerSpot(openFrame(waiting()), "hot160"));
  const done = waiting();
  done.status = "done";
  assert.ok(loadDraft(store, "AUD-1", done)); // the same plan: its own
  done.studio.boxes.push({ box_id: 9, state: "ask", reason: "ask" });
  assert.equal(loadDraft(store, "AUD-1", done), null);
  // a broken draft stays dropped on a waiting frame too
  const changed = waiting();
  changed.studio.lost = [];
  store.setItem("label-studio:draft:v1:AUD-2", JSON.stringify({ ...openFrame(waiting()), spots: [{ kind: "box", boxId: 99, reason: "ask", answer: null }] }));
  assert.equal(loadDraft(store, "AUD-2", changed), null);
});

// --- the day strip, the look back and the 409s ------------------------------------------------------------------------

test("a day mark opens a frame saved or closed by itself, never the frame on screen or the person's own", () => {
  const entry = (status: string, audit_id = "B") => ({ audit_id, time: "07:20", purpose: "scoring" as const, status });
  assert.equal(dayMarkOpens(entry("done"), "A", null), true);
  assert.equal(dayMarkOpens(entry("kept"), "A", null), true);
  assert.equal(dayMarkOpens(entry("pending"), "A", null), false); // a waiting frame is reached in order
  assert.equal(dayMarkOpens(entry("skipped"), "A", null), false);
  assert.equal(dayMarkOpens(entry("done", "A"), "A", null), false); // on screen
  assert.equal(dayMarkOpens(entry("done", "H"), "A", "H"), false); // the frame a look back returns to
});

test("a look back says what the frame is", () => {
  assert.equal(
    lookBackNote("kept"),
    "Nothing was new on this frame, so it closed by itself. Change an answer and save to make it yours."
  );
  assert.equal(lookBackNote("done"), "This frame is already saved. Change what is wrong and save.");
});

test("after a look back's save: back to the person's frame, unless the save closed it; then the next of the list", () => {
  const home = { id: "H", waiting: true };
  const done = { waiting: false }; // a look back is always of a finished frame
  assert.deepEqual(afterSave(done, home, [], "H"), { to: "home" });
  assert.deepEqual(afterSave(done, home, ["X", "Y"], "H"), { to: "home" });
  // closed by that save: on to the next of the person's own list, never to the frame the server names (M7)
  assert.deepEqual(afterSave(done, home, ["X", "H"], "Z"), { to: "next", next: null });
  assert.deepEqual(afterSave(done, home, ["H"], null), { to: "next", next: null });
  // a frame that was not waiting (relabelling a done frame) is gone back to
  assert.deepEqual(afterSave(done, { id: "H", waiting: false }, ["H"], null), { to: "home" });
});

test("the frame the server names next is followed only after saving a frame that was waiting when it was opened", () => {
  assert.deepEqual(afterSave({ waiting: true }, null, ["B"], "C"), { to: "next", next: "C" });
  assert.deepEqual(afterSave({ waiting: true }, null, [], null), { to: "next", next: null });
  // a finished frame of a relabel list: the walk goes to the next of its own list, whatever the server names
  assert.deepEqual(afterSave({ waiting: false }, null, [], "C"), { to: "next", next: null });
});

test("the walk through a worklist job passes over the frames the day strip reports kept or done", () => {
  const day = ["pending", "done", "kept", "skipped", "pending"].map((status, i) => ({
    audit_id: `F${i}`,
    time: "06:00",
    purpose: "scoring" as const,
    status,
  }));
  const f = frameOf({ keeping: true, day });
  assert.deepEqual(passedOver(f, false), ["F1", "F2"]);
  const ids = ["F0", "F1", "F2", "F3", "F4"];
  assert.equal(nextInList(ids, 0, new Set(passedOver(f, false))), 3);
  // a list opened to relabel finished frames is walked as given
  assert.deepEqual(passedOver(f, true), []);
  assert.equal(nextInList(ids, 0, new Set(passedOver(f, true))), 1);
  // with keeping off the walk is as it was: nothing passed over
  assert.deepEqual(passedOver(frameOf({ keeping: false, day }), false), []);
});

test("a save sends the version of the finished frame it was made for; a waiting frame has none", () => {
  const s = answerSpot(openFrame(mixed()), "hot160");
  assert.equal("version" in toSaveBody(s), false);
  assert.equal("version" in toSaveBody(s, null), false);
  assert.deepEqual(toSaveBody(s, "0123456789abcdef"), { ...toSaveBody(s), version: "0123456789abcdef" });
});

test("a refused save says what happened: a look back or a changed frame never says the plan changed", () => {
  assert.equal(conflictNote("PLAN_CHANGED", false), NOT_SAVED_CHANGED);
  assert.equal(conflictNote("FRAME_CHANGED", false), FRAME_CHANGED_NOTE);
  assert.equal(conflictNote("FRAME_CHANGED", true), FRAME_CHANGED_NOTE);
  assert.equal(conflictNote("PLAN_CHANGED", true), FRAME_CHANGED_NOTE);
  assert.equal(conflictNote(undefined, true), FRAME_CHANGED_NOTE);
  assert.match(FRAME_CHANGED_NOTE, /^Not saved: /);
  assert.match(FRAME_CHANGED_NOTE, /changed while it was open/);
  assert.match(FRAME_CHANGED_NOTE, /again/);
  assert.equal(FRAME_CHANGED_NOTE.split(". ").length, 1); // one sentence
});

test("whether the draft of the frame a look back closed held work of the person's own", () => {
  const store = new Store();
  assert.equal(draftHeldWork(store, "H"), false); // no draft
  const f = waiting();
  saveDraft(store, "H", openFrame(f)); // opened, nothing done
  assert.equal(draftHeldWork(store, "H"), false);
  saveDraft(store, "H", answerSpot(openFrame(f), "hot160")); // an answer
  assert.equal(draftHeldWork(store, "H"), true);
  let s = openFrame(f);
  s = goToSpot(s, 3);
  saveDraft(store, "H", resolveLost(s, "gone")); // a lost result
  assert.equal(draftHeldWork(store, "H"), true);
  const kept = { ...openFrame(f), phase: "missed" as const, spots: [] };
  saveDraft(store, "H", kept); // only the kept mark the server offers: not the person's
  assert.equal(draftHeldWork(store, "H"), false);
  saveDraft(store, "H", nameMark(placeMark(kept, 5, 6), "hot160")); // a mark of their own
  assert.equal(draftHeldWork(store, "H"), true);
  saveDraft(store, "H", removeMark(kept, 0)); // a kept mark removed only: no answer, result or mark of theirs
  assert.equal(draftHeldWork(store, "H"), false);
  store.setItem("label-studio:draft:v1:H", "{not json");
  assert.equal(draftHeldWork(store, "H"), false);
  // the words: one sentence, on the next frame or at the end of the list
  assert.match(CLOSED_WITH_YOUR_WORK.on, /closed by itself/);
  assert.match(CLOSED_WITH_YOUR_WORK.on, /not stored/);
  assert.match(CLOSED_WITH_YOUR_WORK.on, /day strip/);
  assert.match(CLOSED_WITH_YOUR_WORK.end, /not stored/);
  assert.doesNotMatch(CLOSED_WITH_YOUR_WORK.end, /day strip/);
  for (const text of Object.values(CLOSED_WITH_YOUR_WORK)) assert.equal(text.split(". ").length, 1);
});

test("a lost spot says what was there, and when", () => {
  assert.equal(lostWasText("06:20", "Slide Hot & Spicy 160g"), "At 06:20 this was Slide Hot & Spicy 160g.");
  assert.equal(lostWasText(null, "Slide Hot & Spicy 160g"), "This was Slide Hot & Spicy 160g.");
});

test("the day strip's count is the hourly frames that still wait", () => {
  const frame = (purpose: "scoring" | "training" | "review" | "compare", status: string) => ({ audit_id: "F", time: "06:00", purpose, status });
  const day = [
    frame("scoring", "pending"),
    frame("training", "pending"),
    frame("scoring", "done"),
    frame("training", "kept"),
    frame("scoring", "skipped"),
    frame("review", "pending"), // no frame of an hour: the list on the page does not promise it
    frame("compare", "pending"),
  ];
  assert.equal(leftInDay(day), 2);
  assert.equal(leftInDay([]), 0);
});

test("the legend names only the marks that are on the picture", () => {
  const box = (boxId: number, answer: string | null) => ({ kind: "box" as const, boxId, reason: "ask" as const, answer });
  const lost = (result: "still" | "gone" | "other" | null, answer: string | null = null) => ({
    kind: "lost" as const,
    lostId: "L1",
    box: [1, 2, 3, 4] as [number, number, number, number],
    result,
    answer,
  });
  const kept = (box_id: number, answer: string, by: "you" | "machine") => ({ box_id, state: "kept" as const, answer, from_time: "06:20", by });
  const mark = { sku_id: "a", x: 1, y: 2, kept: true };
  const legend = (spots: FrameState["spots"], boxes: Studio["boxes"] = [], marks: FrameState["marks"] = [], hidden = false) =>
    legendEntries(boxes, { spots, marks }, hidden);

  // "needs you" only while a box waits, in either step
  assert.deepEqual(legend([box(1, "a"), box(2, null)]), ["needs"]);
  assert.deepEqual(legend([box(1, "a")]), []);
  assert.deepEqual(legend([lost(null)]), ["needs"]);
  assert.deepEqual(legend([lost("other")]), ["needs"]);
  assert.deepEqual(legend([lost("gone"), lost("still")]), []);
  // the two answers with a colour of their own
  assert.deepEqual(legend([box(1, "cant_tell"), box(2, "not_ours"), box(3, null)]), ["needs", "not_ours", "cant_tell"]);
  assert.deepEqual(legend([lost("other", "not_ours")]), ["not_ours"]);
  assert.deepEqual(legend([box(1, "a")], [kept(4, "not_ours", "you"), kept(5, "cant_tell", "you")]), ["kept", "not_ours", "cant_tell"]);
  // kept boxes: by the machine when no person gave any; a box asked again is a spot, not a kept box
  assert.deepEqual(legend([], [kept(4, "a", "you"), kept(5, "a", "machine")]), ["kept"]);
  assert.deepEqual(legend([], [kept(4, "a", "machine")]), ["machine"]);
  assert.deepEqual(legend([box(4, null)], [kept(4, "not_ours", "you")]), ["needs"]);
  // a missed unit once a mark is there
  assert.deepEqual(legend([box(1, "a")], [], [mark]), ["missed"]);
  // boxes hidden (key H): only the dots stay on the picture
  assert.deepEqual(legend([box(1, "not_ours"), box(2, null)], [kept(4, "a", "you")], [mark], true), ["missed"]);
  assert.deepEqual(legend([box(2, null)], [], [], true), []);
});

test("the frames a day reports finished", () => {
  const day = ["pending", "done", "kept", "skipped", "pending"].map((status, i) => ({
    audit_id: `F${i}`,
    time: "06:00",
    purpose: "scoring" as const,
    status,
  }));
  assert.deepEqual(finishedInDay(day), ["F1", "F2", "F3"]);
  assert.deepEqual(finishedInDay([]), []);
});

test("a refused save of a waiting frame: opened again while it waits, gone on from once it is finished", () => {
  assert.equal(afterConflict(true, "pending"), "reopened");
  assert.equal(afterConflict(true, "done"), "finished");
  assert.equal(afterConflict(true, "skipped"), "finished");
  // a frame that was already done when opened (relabelling) is opened again
  assert.equal(afterConflict(false, "done"), "reopened");
});

test("a draft belongs to the account that wrote it", () => {
  const kept = new Map<string, string>();
  const store = { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => void kept.set(k, v), removeItem: (k: string) => void kept.delete(k) };
  ownDrafts(store, "sub-anna").setItem("k", "anna's");
  assert.equal(ownDrafts(store, "sub-anna").getItem("k"), "anna's");
  assert.equal(ownDrafts(store, "sub-bao").getItem("k"), null);
  ownDrafts(store, "sub-bao").removeItem("k");
  assert.equal(ownDrafts(store, "sub-anna").getItem("k"), "anna's");
});
