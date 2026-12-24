// The answers the team gives about one reading: what is sent, and what is said back.
import type { ApiProductDetail, ApiValidation } from "./api-types";
import { count } from "./format.ts";
import { timeText } from "./time.ts";

export type Wrong = { kind: "product"; sku: string } | { kind: "number"; units: number } | { kind: "none" };
export type Answer = { action: "confirm" | "unsure" | "not_ours" } | { action: "correct"; wrong: Wrong };
export type Reading = {
  store_id: string;
  queue_key?: string;
  reading_id?: string;
  capture_id?: string;
  sku_id: string;
  unit_count: number;
};

/**
 * The reading behind a card's photo, to be corrected; null when it cannot be named. Its number is the outlines in the
 * photo: unit_count is counted down to 0 once the product is missed, while the photo stays.
 */
export function cardReading(
  cv: Pick<ApiProductDetail["cv_output"], "store_id" | "reading_id" | "capture_id" | "bounding_box">,
  sku: string
): Reading | null {
  if (!cv.store_id || !cv.reading_id) return null;
  return { store_id: cv.store_id, reading_id: cv.reading_id, capture_id: cv.capture_id ?? undefined, sku_id: sku, unit_count: cv.bounding_box.length };
}

const NOT_THERE = "Not on the shelf (false reading)";

/** A correction under the backend's names; null when it changes nothing. */
export function wrongPayload(
  wrong: Wrong,
  reading: { sku_id: string; unit_count: number }
): { corrected_sku_id?: string; corrected_unit_count?: number; discrepancy_category: string } | null {
  if (wrong.kind === "none") return { corrected_unit_count: 0, discrepancy_category: NOT_THERE };
  if (wrong.kind === "number") {
    if (wrong.units === reading.unit_count) return null;
    return { corrected_unit_count: wrong.units, discrepancy_category: "Count Mismatch" };
  }
  if (wrong.sku === reading.sku_id) return null;
  return { corrected_sku_id: wrong.sku, discrepancy_category: reading.sku_id === "UNRECOGNIZED" ? "Unrecognized SKU" : "Wrong SKU" };
}

/** The body of POST /corrections, keyed to the reading that was looked at; null when there is nothing to save. */
export function answerPayload(reading: Reading, answer: Answer) {
  const { store_id, queue_key, reading_id, capture_id, sku_id } = reading;
  const keys = { store_id, queue_key, reading_id, capture_id, sku_id };
  if (answer.action !== "correct") return { ...keys, action: answer.action };
  const correction = wrongPayload(answer.wrong, reading);
  return correction && { ...keys, action: answer.action, ...correction };
}

function answerText(v: ApiValidation, sku: string): string | null {
  if (v.answer === "right") return "Checked: right.";
  if (v.answer === "unsure") return "Checked: unsure.";
  if (v.answer === "not_ours") return "Checked: not one of ours.";
  if (v.answer !== "wrong") return null;
  if (v.expected_label && v.expected_label !== sku) return `Checked: wrong, it is ${v.expected_label}.`;
  const units = v.corrected_unit_count;
  if (v.mismatch_type === NOT_THERE || units === 0) return "Checked: wrong, it is not on the shelf.";
  if (units === undefined || units === null) return "Checked: wrong.";
  return `Checked: wrong, there ${units === 1 ? "is" : "are"} ${count(units, "unit")}.`;
}

/** What was answered about a reading. A backend that sends no `answer` has nothing to say. */
export function checkedText(v: ApiValidation | undefined, sku: string, now: Date): string | null {
  const text = v && answerText(v, sku);
  if (!v || !text) return null;
  return v.reviewed_at ? `${text} ${timeText(v.reviewed_at, now)}` : text;
}

/** After each answer, of a reading or of an alert: "Saved. 153 left.". undefined: the answer was not one of a row. */
export const savedText = (left?: number): string => (left ? `Saved. ${left.toLocaleString("en-US")} left.` : "Saved.");

/** What the form "What is wrong?" holds: the correction, or what is still missing in it, said beside the button that waits. */
export function wrongOf(
  kind: Wrong["kind"] | null,
  sku: string,
  units: string,
  reading: { sku_id: string; unit_count: number }
): { wrong: Wrong; missing: null } | { wrong: null; missing: string } {
  const lacks = (missing: string) => ({ wrong: null, missing });
  if (kind === null) return lacks("Choose what is wrong.");
  if (kind === "product" && !sku) return lacks("Choose the product.");
  if (kind === "number") {
    if (units.trim() === "") return lacks("Type the number of units.");
    if (Number(units) === 0) return lacks("For none, choose: It is not on the shelf.");
    if (!/^[1-9]\d?$/.test(units)) return lacks("Type a number from 1 to 99.");
    if (Number(units) === reading.unit_count) return lacks("That is the number read.");
  }
  const wrong: Wrong = kind === "product" ? { kind, sku } : kind === "number" ? { kind, units: Number(units) } : { kind };
  return wrongPayload(wrong, reading) ? { wrong, missing: null } : lacks("That is what was read.");
}

type Item = { reading_id: string };

/**
 * The readings in hand keep their places through a fresh read of the queue; new ones join at the end. One that no
 * longer waits was answered by someone else and leaves, unless it is in `keep` (answered here).
 */
export function mergeReadings<T extends Item>(current: T[], waiting: T[], keep: ReadonlySet<string>): T[] {
  const latest = new Map(waiting.map((item) => [item.reading_id, item]));
  const kept = current.filter((item) => latest.has(item.reading_id) || keep.has(item.reading_id));
  return [
    ...kept.map((item) => latest.get(item.reading_id) ?? item),
    ...waiting.filter((item) => !current.some((c) => c.reading_id === item.reading_id)),
  ];
}

/** Puts the product's newer reading where the replaced one stood; with none, the old one leaves. */
export function replaceReading<T extends Item>(list: T[], index: number, newer: string | null): T[] {
  const next = list.find((item) => item.reading_id === newer);
  return list.flatMap((item, i) => {
    if (i === index) return next ? [next] : [];
    return item === next ? [] : [item];
  });
}

/** The next reading nobody has answered, looking on from here and then from the start; list.length when done. */
export function nextUnanswered<T extends Item>(list: T[], answered: ReadonlySet<string>, index: number): number {
  for (let step = 1; step <= list.length; step++) {
    const at = (index + step) % list.length;
    if (!answered.has(list[at].reading_id)) return at;
  }
  return list.length;
}

/** The window of readings to check: what it lists, which one is open (null: none left), and what was answered here. */
export type Check<T> = { list: T[]; current: string | null; done: string[]; answers: ReadonlyMap<string, Answer> };

export function startCheck<T extends Item>(waiting: T[]): Check<T> {
  return { list: waiting, current: waiting[0]?.reading_id ?? null, done: [], answers: new Map() };
}

export function afterAnswer<T extends Item>(check: Check<T>, id: string, answer: Answer): Check<T> {
  const answers = new Map(check.answers).set(id, answer);
  const at = check.list.findIndex((item) => item.reading_id === id);
  return {
    ...check,
    answers,
    done: check.done.includes(id) ? check.done : [...check.done, id],
    current: check.list[nextUnanswered(check.list, new Set(answers.keys()), at)]?.reading_id ?? null,
  };
}

/** The open reading stays; when it left the list, or none was open, the next one nobody answered opens. */
function stillOpen<T extends Item>(before: T[], after: T[], current: string | null, answers: ReadonlyMap<string, Answer>): string | null {
  const has = (id: string) => after.some((item) => item.reading_id === id);
  if (current && has(current)) return current;
  const at = before.findIndex((item) => item.reading_id === current);
  const order = [...before.slice(at + 1), ...before.slice(0, at + 1), ...after];
  return order.find((item) => has(item.reading_id) && !answers.has(item.reading_id))?.reading_id ?? null;
}

/** A fresh queue has come. `sending` is on its way to be saved: the queue may know before the save has returned. When
 * the shelf was read again, the row of the open reading names a newer one: the open one stays, with the answer being
 * filled in, and the newer one joins the list once the open one is answered. */
export function afterQueue<T extends Item & { queue_key?: string }>(check: Check<T>, waiting: T[], sending: string | null = null): Check<T> {
  const keep = new Set(check.answers.keys());
  if (sending) keep.add(sending);
  const open = check.list.find((item) => item.reading_id === check.current);
  const replaced = open?.queue_key !== undefined && !waiting.some((item) => item.reading_id === open.reading_id);
  const newer = replaced ? waiting.find((item) => item.queue_key === open.queue_key) : undefined;
  if (open && newer) keep.add(open.reading_id);
  const list = mergeReadings(check.list, newer ? waiting.filter((item) => item !== newer) : waiting, keep);
  return { ...check, list, current: stillOpen(check.list, list, check.current, check.answers) };
}

/** The backend refused an answer (409): the product has been read again since. The old reading is forgotten. */
export function afterReplaced<T extends Item & { queue_key?: string }>(
  check: Check<T>,
  old: { reading_id?: string; queue_key?: string },
  waiting: T[]
): Check<T> {
  const newer = waiting.find((item) => item.queue_key === old.queue_key && item.reading_id !== old.reading_id)?.reading_id;
  const answers = new Map(check.answers);
  answers.delete(old.reading_id ?? "");
  const merged = mergeReadings(check.list, waiting, new Set([...answers.keys(), old.reading_id ?? ""]));
  const at = merged.findIndex((item) => item.reading_id === old.reading_id);
  const list = at === -1 ? merged : replaceReading(merged, at, newer ?? null);
  return {
    list,
    answers,
    done: check.done.filter((id) => id !== old.reading_id),
    current: newer ?? stillOpen(merged, list, old.reading_id ?? null, answers),
  };
}
