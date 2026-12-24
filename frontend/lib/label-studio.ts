/**
 * One frame's state in the label studio, and every rule that changes it. Plain objects and pure functions: no React,
 * no DOM, no network. Each function returns a new state and leaves its argument alone.
 *
 * A frame has two steps: "spots" (each asked box, and each unit that has no box here now, gets one answer) and
 * "missed" (the person marks cans nobody drew a box on). The browser sends only what the person did; kept answers are
 * filled in by the server (spec docs/superpowers/specs/2026-12-02-label-studio-design.md, 5.5 and 5.7).
 */

import type { ApiStudioDayFrame, ApiStudioFrame, ApiStudioSave } from "./api-types";
import { FLAVOUR_KEYS } from "./audit-labeling.ts";

/** A product label, or "not_ours", "not_goods", "cant_tell". */
export type Answer = string;
export type Reason = "ask" | "unsure" | "new" | "diff" | "check" | "again";
export type LostResult = "still" | "gone" | "other";

export type Spot =
  | { kind: "box"; boxId: number; reason: Reason; answer: Answer | null }
  | {
      kind: "lost";
      lostId: string;
      box: [number, number, number, number];
      result: LostResult | null;
      answer: Answer | null;
    };

export interface Mark {
  sku_id: string | null;
  look_alikes?: string[];
  x: number;
  y: number;
  kept?: boolean;
  from_time?: string | null;
}

export interface FrameState {
  phase: "spots" | "missed";
  spots: Spot[];
  active: number;
  marks: Mark[];
  pending: { x: number; y: number } | null;
  /** The box asked again: the earlier answer, the person's first answer and whether it matched. */
  check: { boxId: number; first: Answer | null; same: boolean | null; earlier: Answer | null } | null;
  /** The places of the kept marks the person removed: a kept mark the server offers there again stays removed. */
  removed: { x: number; y: number }[];
  /** JSON snapshots of this state without this list, oldest first. */
  undo: string[];
}

const UNDO_LIMIT = 80;
const SPECIAL: readonly Answer[] = ["not_ours", "not_goods", "cant_tell"];
const isProduct = (answer: Answer) => !SPECIAL.includes(answer);

// --- opening a frame ----------------------------------------------------------------------------------------------

function boxEntry(frame: ApiStudioFrame, boxId: number) {
  return frame.studio.boxes.find((b) => b.box_id === boxId);
}

export function openFrame(frame: ApiStudioFrame): FrameState {
  const prefill = new Map(frame.studio.prefill.map((p) => [p.box_id, p.answer]));
  const spots: Spot[] = [];
  for (const entry of frame.studio.boxes) {
    if (entry.state !== "ask") continue;
    spots.push({ kind: "box", boxId: entry.box_id, reason: entry.reason, answer: prefill.get(entry.box_id) ?? null });
  }
  for (const lost of frame.studio.lost) {
    spots.push({ kind: "lost", lostId: lost.lost_id, box: lost.box, result: null, answer: null });
  }
  const marks: Mark[] = (frame.studio.marks.length ? frame.studio.marks : frame.missed).map((m) => ({ ...m }));
  const checkId = frame.studio.check;
  const entry = checkId === null ? undefined : boxEntry(frame, checkId);
  const earlier = entry && entry.state === "ask" ? (entry.earlier?.answer ?? null) : null;
  const state: FrameState = {
    phase: spots.length ? "spots" : "missed",
    spots,
    active: 0,
    marks,
    pending: null,
    check: checkId === null ? null : { boxId: checkId, first: null, same: null, earlier },
    removed: [],
    undo: [],
  };
  return { ...state, active: Math.max(0, firstUnanswered(state)) };
}

// --- reading the state --------------------------------------------------------------------------------------------

/** A box spot is answered when it has an answer; a lost spot when it is still or gone, or other with a product. */
function isAnswered(spot: Spot): boolean {
  if (spot.kind === "box") return spot.answer !== null;
  return spot.result === "still" || spot.result === "gone" || (spot.result === "other" && spot.answer !== null);
}

function firstUnanswered(s: FrameState): number {
  return s.spots.findIndex((p) => !isAnswered(p));
}

export function spotsLeft(s: FrameState): number {
  return s.spots.filter((p) => !isAnswered(p)).length;
}

export function canSave(s: FrameState): boolean {
  return s.phase === "missed" && spotsLeft(s) === 0 && s.pending === null;
}

// --- changing the state -------------------------------------------------------------------------------------------

function snapshot(s: FrameState): string {
  // `undo: undefined` drops the list from the JSON
  return JSON.stringify({ ...s, undo: undefined });
}

/** The state after a change, with the state before it on the undo list (at most UNDO_LIMIT kept). */
function commit(before: FrameState, after: FrameState): FrameState {
  return { ...after, undo: [...before.undo, snapshot(before)].slice(-UNDO_LIMIT) };
}

/** Moves to the next unanswered spot after `from`, wrapping; to the missed step when none is left. */
function advance(s: FrameState, from: number): FrameState {
  const n = s.spots.length;
  for (let step = 1; step <= n; step++) {
    const index = (from + step) % n;
    if (!isAnswered(s.spots[index])) return { ...s, active: index, phase: "spots" };
  }
  return { ...s, phase: "missed" };
}

function withSpot(s: FrameState, index: number, spot: Spot): FrameState {
  return { ...s, spots: s.spots.map((p, i) => (i === index ? spot : p)) };
}

/** Records the first answer given to the box asked again, and whether it matched the earlier one. */
function noteCheck(s: FrameState, boxId: number, answer: Answer): FrameState["check"] {
  const check = s.check;
  if (!check || check.boxId !== boxId || check.first !== null) return check;
  return { ...check, first: answer, same: check.earlier === null ? null : answer === check.earlier };
}

function setBoxAnswer(s: FrameState, index: number, answer: Answer): FrameState {
  const spot = s.spots[index];
  if (!spot || spot.kind !== "box") return s;
  const next = withSpot({ ...s, check: noteCheck(s, spot.boxId, answer) }, index, { ...spot, answer });
  return advance(next, index);
}

export function answerSpot(s: FrameState, answer: Answer): FrameState {
  const spot = s.spots[s.active];
  if (!spot) return s;
  if (spot.kind === "box") return commit(s, setBoxAnswer(s, s.active, answer));
  if (spot.result !== "other" || !isProduct(answer)) return s; // a lost unit takes a product only after "other"
  return commit(s, advance(withSpot(s, s.active, { ...spot, answer }), s.active));
}

export function resolveLost(s: FrameState, result: LostResult): FrameState {
  const spot = s.spots[s.active];
  if (!spot || spot.kind !== "lost") return s;
  const answer = result === "other" ? spot.answer : null;
  const next = withSpot(s, s.active, { ...spot, result, answer });
  return commit(s, result === "other" && answer === null ? next : advance(next, s.active));
}

/** Asks a box again: a spot already there becomes active (as goToSpot); a kept box gets a new spot, reason "again". A
 * box the frame does not have changes nothing. A pending mark is dropped; undo brings it back. */
export function reopenBox(s: FrameState, boxId: number, frame: ApiStudioFrame): FrameState {
  if (!boxEntry(frame, boxId)) return s;
  const index = s.spots.findIndex((p) => p.kind === "box" && p.boxId === boxId);
  if (index >= 0) return goToSpot(s, index);
  const spots: Spot[] = [...s.spots, { kind: "box", boxId, reason: "again", answer: null }];
  return commit(s, { ...s, spots, active: spots.length - 1, phase: "spots", pending: null });
}

/** Navigation only (no undo step); stays inside the list. */
export function moveSpot(s: FrameState, step: 1 | -1): FrameState {
  if (!s.spots.length) return s;
  const active = Math.min(s.spots.length - 1, Math.max(0, s.active + step));
  return active === s.active ? s : { ...s, active };
}

/** Spot `index` becomes the active one and the spots step is shown, also from the missed step (a click on a spot of the
 * picture, or going back to the spots). Navigation only (no undo step), except that a pending mark is dropped: then it
 * is one undo step, which brings the point back. An index outside the list changes nothing. */
export function goToSpot(s: FrameState, index: number): FrameState {
  if (index < 0 || index >= s.spots.length) return s;
  if (s.pending) return commit(s, { ...s, active: index, phase: "spots", pending: null });
  return { ...s, active: index, phase: "spots" };
}

export function nextStep(s: FrameState): FrameState {
  if (s.phase !== "spots" || spotsLeft(s) > 0) return s;
  return commit(s, { ...s, phase: "missed" });
}

export function placeMark(s: FrameState, x: number, y: number): FrameState {
  if (s.phase !== "missed") return s;
  return commit(s, { ...s, pending: { x, y } });
}

/** Turns the pending point into a mark; `sku` null with `lookAlikes` is the "flavour not visible" mark. */
export function nameMark(s: FrameState, sku: string | null, lookAlikes?: string[]): FrameState {
  if (!s.pending) return s;
  const mark: Mark = lookAlikes ? { sku_id: sku, look_alikes: lookAlikes, ...s.pending } : { sku_id: sku, ...s.pending };
  return commit(s, { ...s, marks: [...s.marks, mark], pending: null });
}

/** Drops the point clicked for a mark that has no product yet (Esc); undo brings it back. */
export function cancelMark(s: FrameState): FrameState {
  if (!s.pending) return s;
  return commit(s, { ...s, pending: null });
}

/** Removes a mark; a kept one's place is remembered (FrameState.removed), so a reload does not bring it back. */
export function removeMark(s: FrameState, index: number): FrameState {
  if (index < 0 || index >= s.marks.length) return s;
  const mark = s.marks[index];
  const removed = mark.kept ? [...s.removed, { x: mark.x, y: mark.y }] : s.removed;
  return commit(s, { ...s, marks: s.marks.filter((_, i) => i !== index), removed });
}

/** On the box asked again, once the person answered it: puts the earlier answer back (what the person first said stays
 * on record). Before that first answer it changes nothing, so the earlier answer is never shown early. */
export function keepEarlier(s: FrameState, frame: ApiStudioFrame): FrameState {
  const check = s.check;
  if (!check || check.first === null) return s;
  const entry = boxEntry(frame, check.boxId);
  const earlier = entry && entry.state === "ask" ? entry.earlier?.answer : undefined;
  const index = s.spots.findIndex((p) => p.kind === "box" && p.boxId === check.boxId);
  if (!earlier || index < 0) return s;
  return commit(s, setBoxAnswer(s, index, earlier));
}

export function undo(s: FrameState): FrameState {
  const last = s.undo[s.undo.length - 1];
  if (last === undefined) return s;
  return { ...(JSON.parse(last) as Omit<FrameState, "undo">), undo: s.undo.slice(0, -1) };
}

// --- keys ---------------------------------------------------------------------------------------------------------

/** What a key answers on a spot: "1" the model's own name (only when the box shows one), "3" not ours, "4" can't
 * tell, the flavour keys the n-th look-alike; on a lost spot "1" still there, "2" gone, "3" something else. */
export function answerForKey(key: string, spot: Spot, frame: ApiStudioFrame): Answer | LostResult | null {
  if (spot.kind === "lost") return ({ "1": "still", "2": "gone", "3": "other" } as Record<string, LostResult>)[key] ?? null;
  const box = frame.ai_boxes.find((b) => b.box_id === spot.boxId);
  if (key === "1") return box?.sku_id ?? null;
  if (key === "3") return "not_ours";
  if (key === "4") return "cant_tell";
  const index = FLAVOUR_KEYS.indexOf(key.toLowerCase());
  return index < 0 ? null : (box?.look_alikes?.[index] ?? null);
}

// --- saving -------------------------------------------------------------------------------------------------------

/** What a save sends: only what the person did, and, for a finished frame, the `version` of its stored answers its GET
 * served (the server refuses the save when they changed meanwhile); a waiting frame has none. */
export function toSaveBody(s: FrameState, version: string | null = null): ApiStudioSave {
  const answers: ApiStudioSave["answers"] = [];
  const lost: ApiStudioSave["lost"] = [];
  for (const spot of s.spots) {
    if (spot.kind === "box") {
      if (spot.answer !== null) answers.push({ box_id: spot.boxId, answer: spot.answer });
    } else if (spot.result !== null) {
      lost.push(
        spot.result === "other" && spot.answer !== null
          ? { lost_id: spot.lostId, result: spot.result, answer: spot.answer }
          : { lost_id: spot.lostId, result: spot.result }
      );
    }
  }
  const missed = s.marks.map((m) => {
    const point = { sku_id: m.sku_id, x: Math.round(m.x), y: Math.round(m.y) };
    return m.look_alikes ? { sku_id: m.sku_id, look_alikes: m.look_alikes, x: point.x, y: point.y } : point;
  });
  const check = s.check && s.check.first !== null ? { box_id: s.check.boxId, first: s.check.first } : null;
  return version === null ? { answers, lost, missed, check } : { answers, lost, missed, check, version };
}

// --- the walk through a list of frames ----------------------------------------------------------------------------

/** When the server names no next frame: the place in `auditIds` after `cursor` of the first frame not settled in this
 * session (closed by a save, saved or skipped, or passed over: passedOver), or null when none is left and the studio
 * closes. */
export function nextInList(auditIds: readonly string[], cursor: number, settled: ReadonlySet<string>): number | null {
  for (let i = Math.max(0, cursor + 1); i < auditIds.length; i++) if (!settled.has(auditIds[i])) return i;
  return null;
}

/** Where the walk goes once a frame is done with (saved, skipped, finished meanwhile): the frame the server names
 * (`at` its place in `auditIds`, -1 when it is not in it), else the next of the list not settled (nextInList), with
 * `note.on` to read there. With none left the studio closes, unless there is a note about the frame just left (it was
 * finished meanwhile, so the person's answers on it were not saved): then it stays open on `note.end`, with Close. */
export function walkOn(
  auditIds: readonly string[],
  cursor: number,
  settled: ReadonlySet<string>,
  next: string | null,
  note: { on: string; end: string } | null = null
): { to: "frame"; id: string; at: number; message: string | null } | { to: "close" } | { to: "stay"; message: string } {
  const message = note?.on ?? null;
  if (next) return { to: "frame", id: next, at: auditIds.indexOf(next), message };
  const at = nextInList(auditIds, cursor, settled);
  if (at !== null) return { to: "frame", id: auditIds[at], at, message };
  return note ? { to: "stay", message: note.end } : { to: "close" };
}

/** The frames a worklist job's walk passes over (I1): those the frame's day strip reports kept (closed by itself) or
 * done, while keeping is on; nobody is given a frame with nothing to ask. A list opened to relabel finished frames (the
 * Model page's "Relabel") is walked as given, and with keeping off the walk is as it always was: none. */
export function passedOver(frame: Pick<ApiStudioFrame, "studio">, relabel: boolean): string[] {
  if (relabel || !frame.studio.keeping) return [];
  return frame.studio.day.filter((d) => d.status === "kept" || d.status === "done").map((d) => d.audit_id);
}

// --- the draft kept in the browser --------------------------------------------------------------------------------

const draftKey = (auditId: string) => `label-studio:draft:v1:${auditId}`;

/** The browser's store as one account sees it: whoever logs in next must not take over a half-labelled frame. */
export function ownDrafts(store: Pick<Storage, "getItem" | "setItem" | "removeItem">, owner: string): Pick<Storage, "getItem" | "setItem" | "removeItem"> {
  const own = (key: string) => `${key}:${owner}`;
  return {
    getItem: (key) => store.getItem(own(key)),
    setItem: (key, value) => store.setItem(own(key), value),
    removeItem: (key) => store.removeItem(own(key)),
  };
}

export function saveDraft(store: Pick<Storage, "setItem">, auditId: string, s: FrameState): void {
  try {
    store.setItem(draftKey(auditId), JSON.stringify({ ...s, undo: [] }));
  } catch {
    // storage full or blocked: the draft is a convenience
  }
}

/** Removes a frame's draft once the frame is saved or skipped. */
export function clearDraft(store: Pick<Storage, "removeItem">, auditId: string): void {
  try {
    store.removeItem(draftKey(auditId));
  } catch {
    // storage blocked: the draft is a convenience
  }
}

const sameSet = (a: (string | number)[], b: (string | number)[]) =>
  a.length === b.length && a.every((x) => b.includes(x));

/** A point of the frame: an object with a finite x and y. */
function isPoint(p: unknown): p is { x: number; y: number } {
  const o = p as { x?: unknown; y?: unknown } | null;
  return typeof o === "object" && o !== null && !Array.isArray(o) && Number.isFinite(o.x) && Number.isFinite(o.y);
}

const isAnswer = (v: unknown) => v === null || typeof v === "string";

/** A stored check (missing reads as none) that is the check the server asks now: same box, same earlier answer. */
function sameCheck(stored: unknown, now: FrameState["check"]): boolean {
  if (stored === undefined || stored === null) return now === null;
  const c = stored as Record<string, unknown>;
  if (typeof c !== "object" || now === null) return false;
  return c.boxId === now.boxId && c.earlier === now.earlier && isAnswer(c.first) && (c.same === null || typeof c.same === "boolean");
}

/** A draft's marks on the frame as the server shows it now (`opened`): the server's kept marks, less any at a place
 * where the person removed a kept mark (whatever its product is now: a corrected source moves the product, not the
 * place), then the person's own marks. */
function marksNow(draft: FrameState, opened: FrameState, removed: FrameState["removed"]): Mark[] {
  const gone = (m: Mark) => removed.some((r) => r.x === m.x && r.y === m.y);
  return [...opened.marks.filter((m) => m.kept && !gone(m)), ...draft.marks.filter((m) => !m.kept)];
}

/** What a draft made for another plan of a waiting frame still gives the frame as the server asks it now (`opened`):
 * the answer of each box still asked (a new check excepted: it is asked fresh), the result of each lost spot still
 * asked; for each box the server now keeps, the person's answer when it differs from the kept one, as an answer given
 * again (an equal one is dropped; a kept box opened to answer again and not answered yet stays open); the marks as
 * marksNow gives them. The first spot left unanswered is active; with none left the draft's step stays. Nothing is
 * pending. */
function carryOver(draft: FrameState, opened: FrameState, frame: ApiStudioFrame, removed: FrameState["removed"]): FrameState {
  const given = new Map(draft.spots.flatMap((p) => (p.kind === "box" && p.answer !== null ? [[p.boxId, p.answer]] : [])));
  const lost = new Map(draft.spots.flatMap((p) => (p.kind === "lost" ? [[p.lostId, p]] : [])));
  const sameCheckNow = sameCheck(draft.check, opened.check);
  const freshCheck = sameCheckNow ? null : (opened.check?.boxId ?? null);
  const spots: Spot[] = opened.spots.map((p) => {
    if (p.kind === "lost") {
      const was = lost.get(p.lostId);
      return was?.kind === "lost" ? { ...p, result: was.result, answer: was.answer } : p;
    }
    const answer = p.boxId === freshCheck ? undefined : given.get(p.boxId);
    return answer === undefined ? p : { ...p, answer };
  });
  const keptNow = new Map(frame.studio.boxes.flatMap((b) => (b.state === "kept" ? [[b.box_id, b.answer]] : [])));
  for (const p of draft.spots) {
    if (p.kind !== "box" || !keptNow.has(p.boxId)) continue;
    const stays = p.answer === null ? p.reason === "again" : p.answer !== keptNow.get(p.boxId);
    if (stays) spots.push({ kind: "box", boxId: p.boxId, reason: "again", answer: p.answer });
  }
  const state: FrameState = {
    phase: draft.phase,
    spots,
    active: 0,
    marks: marksNow(draft, opened, removed),
    pending: null,
    check: sameCheckNow ? (draft.check ?? null) : opened.check,
    removed,
    undo: [],
  };
  const first = firstUnanswered(state);
  return first < 0 ? state : { ...state, phase: "spots", active: first };
}

/** The draft of a frame, or null when there is none, it is not readable, or it would leave the frame stuck (no such
 * step, no such spot, a pending point that is not a point, removed places that are not points). A draft made for the
 * boxes, lost spots and check the server asks now comes back as it was, its marks as marksNow gives them (a kept mark
 * follows a corrected source); one made for another plan comes back for a waiting frame with what still applies
 * (carryOver: what the frame asks changed while the person worked) and is dropped for any other. A draft written
 * without `pending`, `check` or `removed` reads them as null, null and none. */
export function loadDraft(store: Pick<Storage, "getItem">, auditId: string, frame: ApiStudioFrame): FrameState | null {
  try {
    const text = store.getItem(draftKey(auditId));
    if (!text) return null;
    const draft = JSON.parse(text) as FrameState;
    if (!draft || !Array.isArray(draft.spots) || !Array.isArray(draft.marks)) return null;
    const known = new Set(frame.studio.boxes.map((b) => b.box_id));
    const spotOk = (p: Spot) =>
      typeof p === "object" &&
      p !== null &&
      (p.kind === "box" ? known.has(p.boxId) && isAnswer(p.answer) : p.kind === "lost" && typeof p.lostId === "string");
    if (!draft.spots.every(spotOk) || !draft.marks.every(isPoint)) return null;
    if (draft.phase !== "spots" && draft.phase !== "missed") return null;
    if (!Number.isInteger(draft.active) || draft.active < 0 || draft.active >= Math.max(1, draft.spots.length)) return null;
    if (draft.pending !== undefined && draft.pending !== null && !isPoint(draft.pending)) return null;
    const removed: unknown = draft.removed ?? [];
    if (!Array.isArray(removed) || !removed.every(isPoint)) return null;
    const opened = openFrame(frame);
    const boxIds = (spots: Spot[], again: boolean) =>
      spots.flatMap((p) => (p.kind === "box" && (again || p.reason !== "again") ? [p.boxId] : []));
    const lostIds = (spots: Spot[]) => spots.flatMap((p) => (p.kind === "lost" ? [p.lostId] : []));
    const own =
      sameCheck(draft.check, opened.check) &&
      sameSet(boxIds(draft.spots, false), boxIds(opened.spots, true)) &&
      sameSet(lostIds(draft.spots), lostIds(opened.spots));
    if (own) {
      const marks = marksNow(draft, opened, removed);
      return { ...draft, marks, removed, pending: draft.pending ?? null, check: draft.check ?? null, undo: [] };
    }
    return frame.status === "pending" ? carryOver(draft, opened, frame, removed) : null;
  } catch {
    return null;
  }
}

// --- the day strip and the look back ------------------------------------------------------------------------------
// A frame of the day that is saved, or closed by itself, opens from the day strip as a look back: every box is asked
// with its stored answer; saving it stores the frame and goes back to the frame the person was on.

/** Whether a frame's mark on the day strip opens it: saved or closed by itself, and neither the frame on screen nor
 * the frame a look back returns to (`home`). A waiting frame is reached in order, through the worklist. */
export function dayMarkOpens(entry: ApiStudioDayFrame, onScreen: string, home: string | null): boolean {
  return (entry.status === "done" || entry.status === "kept") && entry.audit_id !== onScreen && entry.audit_id !== home;
}

/** The line a look back shows, by the frame's status on the day strip. */
export function lookBackNote(status: string): string {
  return status === "kept"
    ? "Nothing was new on this frame, so it closed by itself. Change an answer and save to make it yours."
    : "This frame is already saved. Change what is wrong and save.";
}

/** Where the studio goes after a save (or a skip) of the frame `saved` (waiting or not when it was opened). From a look
 * back (`home`: the frame the person was on): back to that frame, unless it was waiting and the save closed it by
 * itself; then on to the next of the list. Else on to the frame the server names next, but only when the frame saved
 * was waiting when it was opened (M7): after saving a finished frame (a relabel list, a look back) the server's
 * `next` is not followed and the walk goes to the next of its own list (`next` null). */
export function afterSave(
  saved: { waiting: boolean },
  home: { id: string; waiting: boolean } | null,
  closed: readonly string[],
  next: string | null
): { to: "home" } | { to: "next"; next: string | null } {
  if (home) return home.waiting && closed.includes(home.id) ? { to: "next", next: null } : { to: "home" };
  return { to: "next", next: saved.waiting ? next : null };
}

/** Whether the draft of a frame held work of the person's own: an answer, a lost result or a mark they placed (a kept
 * mark the server offered is not theirs). False without a readable draft. */
export function draftHeldWork(store: Pick<Storage, "getItem">, auditId: string): boolean {
  try {
    const draft = JSON.parse(store.getItem(draftKey(auditId)) ?? "null") as Partial<FrameState> | null;
    const spots = Array.isArray(draft?.spots) ? draft.spots : [];
    const marks = Array.isArray(draft?.marks) ? draft.marks : [];
    const answered = (p: Spot) =>
      typeof p === "object" && p !== null && (p.kind === "box" ? p.answer != null : p.kind === "lost" && p.result != null);
    return spots.some(answered) || marks.some((m) => typeof m === "object" && m !== null && !m.kept);
  } catch {
    return false;
  }
}

/** What the person reads when a look back's save closed the frame they were on while its draft held work of their own
 * (draftHeldWork, M2): on the next frame (`on`), or at the end of the list (`end`, walkOn). */
export const CLOSED_WITH_YOUR_WORK = {
  on: "The frame you were on had nothing new left after this save, so it closed by itself with what was kept, and what you had answered there was not stored; open it from the day strip to change it.",
  end: "The frame you were on had nothing new left after this save, so it closed by itself with what was kept, and what you had answered there was not stored; no frame of this list is left.",
};

/** The frames a camera's day reports finished (saved, closed by itself or skipped): the walk passes them over. */
export function finishedInDay(day: readonly ApiStudioDayFrame[]): string[] {
  return day.filter((d) => d.status === "done" || d.status === "kept" || d.status === "skipped").map((d) => d.audit_id);
}

/** The hourly frames of a day that still wait (the day strip also lists review and comparison frames, which are not
 * counted: no hour owes them). */
export function leftInDay(day: readonly ApiStudioDayFrame[]): number {
  return day.filter((d) => (d.purpose === "scoring" || d.purpose === "training") && d.status === "pending").length;
}

export type LegendEntry = "kept" | "machine" | "needs" | "not_ours" | "cant_tell" | "missed";

/** The legend of the picture names only the marks that are on it: kept boxes (by the machine when no person gave any),
 * "needs you" while a box waits, the two answers that have a colour of their own, and the dots of missed units. With the
 * boxes hidden only the dots are left. */
export function legendEntries(
  boxes: ApiStudioFrame["studio"]["boxes"],
  fs: Pick<FrameState, "spots" | "marks">,
  hidden: boolean
): LegendEntry[] {
  const entries: LegendEntry[] = [];
  if (!hidden) {
    const asked = new Set(fs.spots.flatMap((p) => (p.kind === "box" ? [p.boxId] : [])));
    const kept = boxes.flatMap((b) => (b.state === "kept" && !asked.has(b.box_id) ? [b] : []));
    if (kept.some((b) => b.by !== "machine")) entries.push("kept");
    else if (kept.length > 0) entries.push("machine");
    if (!fs.spots.every(isAnswered)) entries.push("needs");
    const drawn = [...kept.map((b) => b.answer), ...fs.spots.map((p) => p.answer)];
    for (const own of ["not_ours", "cant_tell"] as const) if (drawn.includes(own)) entries.push(own);
  }
  if (fs.marks.length > 0) entries.push("missed");
  return entries;
}

/** A save refused with 409, the frame read again: "finished" when it was waiting when opened and is not now (the system
 * closed it, or someone saved it), else "reopened" with the answers that still apply. */
export function afterConflict(wasWaiting: boolean, status: string): "reopened" | "finished" {
  return wasWaiting && status !== "pending" ? "finished" : "reopened";
}

/** What the person reads after a save refused with 409 when the frame still waits (afterConflict "reopened"). */
export const NOT_SAVED_CHANGED =
  "Not saved: what this frame asks changed while you worked, so it was opened again with your answers that still apply; answer the rest and save.";

/** What the person reads after a save of a finished frame refused because its answers changed while it was open
 * (409 FRAME_CHANGED): it is opened again with its answers as they are now, the person's changes gone. */
export const FRAME_CHANGED_NOTE =
  "Not saved: this frame changed while it was open (someone corrected an answer it keeps), so it is shown again with its answers as they are now and your changes were not saved; make them again.";

/** The words after a save refused with 409 (`code` the error's): a changed frame, or any refusal during a look back
 * (it never asks a plan), says the frame changed; else the plan changed (NOT_SAVED_CHANGED). */
export function conflictNote(code: string | undefined, lookBack: boolean): string {
  return code === "FRAME_CHANGED" || lookBack ? FRAME_CHANGED_NOTE : NOT_SAVED_CHANGED;
}

/** The line above a lost spot's buttons: what the unit was answered as there, and when (without a time when none). */
export function lostWasText(fromTime: string | null, name: string): string {
  return fromTime ? `At ${fromTime} this was ${name}.` : `This was ${name}.`;
}

/** What the person reads when a frame that waited turned out finished (closed by itself or saved by someone): after a
 * refused save ("conflict") or on coming back from a look back ("return"); `on` on the next frame, `end` when it was
 * the last of the list and the studio stays open on it (walkOn). */
export const FINISHED_MEANWHILE: Record<"conflict" | "return", { on: string; end: string }> = {
  conflict: {
    on: "Not saved: this frame was finished meanwhile (it closed by itself or someone saved it), so the studio went on; open it from the day strip to look at it or change it.",
    end: "Not saved: this frame was finished meanwhile (it closed by itself or someone saved it), and no frame of this list is left. Close the studio to see what waits now.",
  },
  return: {
    on: "The frame you were on was finished meanwhile (it closed by itself or someone saved it), so the studio went on; open it from the day strip to look at it.",
    end: "The frame you were on was finished meanwhile (it closed by itself or someone saved it), and no frame of this list is left. Close the studio to see what waits now.",
  },
};
