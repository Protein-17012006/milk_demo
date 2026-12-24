// What the team says about one reading that is wrong: what is sent, and what the card says of an answer.
import type { ApiProductDetail, ApiValidation } from "./api-types";
import { count } from "./format.ts";
import { timeText } from "./time.ts";

export type Wrong = { kind: "product"; sku: string } | { kind: "number"; units: number } | { kind: "none" };
export type Reading = {
  store_id: string;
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
export function answerPayload(reading: Reading, wrong: Wrong) {
  const { store_id, reading_id, capture_id, sku_id } = reading;
  const correction = wrongPayload(wrong, reading);
  return correction && { store_id, reading_id, capture_id, sku_id, action: "correct" as const, ...correction };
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

/** After an answer, about a reading or an alert: "Saved. 153 left.". undefined: the answer was not one of a row. */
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
