// One change of the shelf: when it was, the numbers before and after it, whether it is an alert, and what the team's
// answers to the alerts add up to. Its words are in change-words.ts, those of the Dashboard's day columns in shelf-days.ts.

import type { ApiAlertAccuracy, ApiShelfEvent } from "./api-types";
import { bucketIso, timeText } from "./time.ts";

/** Alerts answered right or wrong before their share is said (ALERT_MIN_VERIFIED of the backend). */
const ALERT_MIN_VERIFIED = 10;

/** The number on the shelf before and after a change; null when an older backend does not say. */
export function levels(e: Partial<Pick<ApiShelfEvent, "level_before" | "level_after">>): { before: number; after: number } | null {
  return typeof e.level_before === "number" && typeof e.level_after === "number" ? { before: e.level_before, after: e.level_after } : null;
}

export const changeTime = (e: Pick<ApiShelfEvent, "at">, now: Date): string => timeText(bucketIso(e.at), now);

/** An alert asks to be confirmed; a restock is good news. */
export const isAlert = (e: Pick<ApiShelfEvent, "type">): boolean => e.type !== "RESTOCKED";

/** Under the answers: what they are for. n: alerts answered right or wrong so far. */
export function confirmText(n: number): string {
  const needed = n < ALERT_MIN_VERIFIED ? ` (${n} of ${ALERT_MIN_VERIFIED} needed)` : "";
  return `Your answers show how often alerts are right${needed}.`;
}

/** "Alerts confirmed right: 7 of 10"; null below 10 answers, where a share would say too much. */
export function accuracyText(a: Pick<ApiAlertAccuracy, "value" | "n"> | null | undefined): string | null {
  if (!a || a.value == null || a.n < ALERT_MIN_VERIFIED) return null;
  return `Alerts confirmed right: ${Math.round(a.value * a.n)} of ${a.n}`;
}
