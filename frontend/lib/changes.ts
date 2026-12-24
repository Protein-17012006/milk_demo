// One change of the shelf: when it was, the numbers before and after it, and whether it is an alert. Its words are in
// change-words.ts, those of the Dashboard's day columns in shelf-days.ts.

import type { ApiShelfEvent } from "./api-types";
import { bucketIso, timeText } from "./time.ts";

/** The number on the shelf before and after a change; null when an older backend does not say. */
export function levels(e: Partial<Pick<ApiShelfEvent, "level_before" | "level_after">>): { before: number; after: number } | null {
  return typeof e.level_before === "number" && typeof e.level_after === "number" ? { before: e.level_before, after: e.level_after } : null;
}

export const changeTime = (e: Pick<ApiShelfEvent, "at">, now: Date): string => timeText(bucketIso(e.at), now);

/** An alert can be answered right or wrong; a restock is good news. */
export const isAlert = (e: Pick<ApiShelfEvent, "type">): boolean => e.type !== "RESTOCKED";
