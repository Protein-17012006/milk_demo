// The changes of the shelf in words: what happened and when, repeats folded into one row, and what the team's answers to
// the alerts add up to. What a day brought one product, in the shelf's own columns, is in shelf-days.ts.

import type { ApiAlertAccuracy, ApiShelfEvent } from "./api-types";
import { bucketIso, dayText, ictClock, ictDay, timeText } from "./time.ts";

/** Alerts answered right or wrong before their share is said (ALERT_MIN_VERIFIED of the backend). */
const ALERT_MIN_VERIFIED = 10;

/** "40 min", "2 h", "7 h 35 min": how long something lasted. */
export function longText(minutes: number): string {
  const [h, min] = [Math.floor(minutes / 60), Math.round(minutes % 60)];
  return [h > 0 && `${h} h`, (min > 0 || h === 0) && `${min} min`].filter(Boolean).join(" ");
}

/** "Low: 2 left", "Out of stock", "Dropped by 4: 8 left", "Restocked by 16: now 24 after 1 h 20 min out of stock". */
export function changeText(e: Pick<ApiShelfEvent, "type" | "delta" | "level_after" | "duration_min">): string {
  switch (e.type) {
    case "LOW_STOCK":
      return `Low: ${e.level_after} left`;
    case "OOS":
      return "Out of stock";
    case "DEPLETED":
      return `Dropped by ${Math.abs(e.delta)}: ${e.level_after} left`;
    case "RESTOCKED": {
      // DynamoDB keeps no nulls, so the field is absent when the restock ended no out-of-stock
      const after = typeof e.duration_min === "number" ? ` after ${longText(e.duration_min)} out of stock` : "";
      return `Restocked by ${Math.abs(e.delta)}: now ${e.level_after}${after}`;
    }
  }
}

const WORDS: Record<ApiShelfEvent["type"], string> = { OOS: "Out of stock", LOW_STOCK: "Low", DEPLETED: "Dropped", RESTOCKED: "Restocked" };

/** The kind of a change that has its two numbers beside it: "Low", "Restocked". */
export const changeWord = (e: Pick<ApiShelfEvent, "type">): string => WORDS[e.type];

/** The number on the shelf before and after a change; null when an older backend does not say. */
export function levels(e: Partial<Pick<ApiShelfEvent, "level_before" | "level_after">>): { before: number; after: number } | null {
  return typeof e.level_before === "number" && typeof e.level_after === "number" ? { before: e.level_before, after: e.level_after } : null;
}

export const changeTime = (e: Pick<ApiShelfEvent, "at">, now: Date): string => timeText(bucketIso(e.at), now);

/** "The shelf was not measured from 20:30, 23 Nov to 08:45" for a change that came after a gap, from the end of the last
 * measured check before it to the start of the first one after; null for a change with no gap. A gap over more than one
 * day says the day it began; the day it ended is that of the change, written beside it. */
export function gapText(e: { after_gap?: boolean; gap_from?: string; gap_to?: string }): string | null {
  if (!e.after_gap || !e.gap_from || !e.gap_to) return null;
  const from = new Date(Date.parse(bucketIso(e.gap_from)) + 5 * 60_000); // a bucket lasts 5 minutes
  const to = bucketIso(e.gap_to);
  const day = ictDay(from) === to.slice(0, 10) ? "" : `, ${dayText(ictDay(from))}`;
  return `The shelf was not measured from ${ictClock(from)}${day} to ${to.slice(11, 16)}`;
}

/** A shelf event with the earlier events it stands for. */
export interface EventFold<T> {
  head: T;
  earlier: T[];
}

/**
 * Folds repeats in a list of events (newest first): an event joins the fold of the same day, store, product and type
 * unless an event of another type for that store and product lies between them. So five low-stock rows of one
 * product read as one row with "+4 earlier", while low, restocked, low stay three rows. A repeat of the day before is
 * not hidden in the row of today: somebody who asks what changed yesterday would think nothing did. Folds keep the
 * place of their newest event.
 */
export function foldEvents<T extends { store_id: string; sku_id: string; type: string; at: string }>(items: T[]): EventFold<T>[] {
  const folds: EventFold<T>[] = [];
  const latest = new Map<string, EventFold<T>>(); // per day, store and product: the fold a same-type event still joins
  for (const item of items) {
    const key = `${item.at.slice(0, 8)}|${item.store_id}|${item.sku_id}`;
    const fold = latest.get(key);
    if (fold && fold.head.type === item.type) {
      fold.earlier.push(item);
      continue;
    }
    const started: EventFold<T> = { head: item, earlier: [] };
    folds.push(started);
    latest.set(key, started);
  }
  return folds;
}

/** The changes of each day, newest day first, as the events come (newest first). day: "2026-12-18". */
export function changesByDay<T extends { store_id: string; sku_id: string; type: string; at: string }>(items: T[]): { day: string; folds: EventFold<T>[] }[] {
  const days: { day: string; folds: EventFold<T>[] }[] = [];
  for (const fold of foldEvents(items)) {
    const day = bucketIso(fold.head.at).slice(0, 10);
    if (days.at(-1)?.day !== day) days.push({ day, folds: [] });
    days.at(-1)?.folds.push(fold);
  }
  return days;
}

/** The label of the button that unfolds a row; null when there is nothing to unfold. more: older changes of that day are
 * not read yet, so the count is only what is known. */
export function earlierText(count: number, more = false): string | null {
  return count > 0 ? `+${count}${more ? " or more" : ""} earlier` : null;
}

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
