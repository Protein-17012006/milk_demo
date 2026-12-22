// The answers the team gives about one reading: what is sent, and what is said back.
import type { ApiValidation } from "./api-types";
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

export function savedText(left: number): string {
  return left > 0 ? `Saved. ${left} left to check.` : "Saved. All readings are checked.";
}

type Item = { reading_id: string };

/** The readings in hand keep their places through a fresh read of the queue; new ones join at the end. */
export function mergeReadings<T extends Item>(current: T[], fresh: T[]): T[] {
  const latest = new Map(fresh.map((item) => [item.reading_id, item]));
  const kept = current.map((item) => latest.get(item.reading_id) ?? item);
  return [...kept, ...fresh.filter((item) => !current.some((c) => c.reading_id === item.reading_id))];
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
