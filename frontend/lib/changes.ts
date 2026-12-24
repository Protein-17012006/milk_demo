// The changes of the shelf in words, for the Dashboard's "What changed": what happened and when, repeats folded into
// one row, and what the team's answers to the alerts add up to.

import type { ApiAlertAccuracy, ApiShelfEvent } from "./api-types";
import type { ShelfNowRow } from "./shelf-now";
import { bucketIso, dayText, ictClock, ictDay, timeText } from "./time.ts";

/** Alerts answered right or wrong before their share is said (ALERT_MIN_VERIFIED of the backend). */
const ALERT_MIN_VERIFIED = 10;

/** "Low: 2 left", "Out of stock", "Dropped by 4: 8 left", "Restocked by 16: now 24 after 80 min out of stock". */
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
      const after = typeof e.duration_min === "number" ? ` after ${e.duration_min} min out of stock` : "";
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

/** "between 20:30 and 08:45 (not measured)" for an event that came after a gap, from the end of the last measured
 * check before it to the start of the first one after; null for an event with no gap. A gap over more than one day
 * says the day it began; the day it ended is that of the change, written just before. */
export function gapText(e: { after_gap?: boolean; gap_from?: string; gap_to?: string }): string | null {
  if (!e.after_gap || !e.gap_from || !e.gap_to) return null;
  const from = new Date(Date.parse(bucketIso(e.gap_from)) + 5 * 60_000); // a bucket lasts 5 minutes
  const to = bucketIso(e.gap_to);
  const day = ictDay(from) === to.slice(0, 10) ? "" : `, ${dayText(ictDay(from))}`;
  return `between ${ictClock(from)}${day} and ${to.slice(11, 16)} (not measured)`;
}

/** The same in few words, for a line that has the time of the change: "not measured from 20:55, 17 Dec". */
export function gapStartText(e: { at: string; after_gap?: boolean; gap_from?: string }): string | null {
  if (!e.after_gap || !e.gap_from) return null;
  const from = new Date(Date.parse(bucketIso(e.gap_from)) + 5 * 60_000);
  const day = ictDay(from) === bucketIso(e.at).slice(0, 10) ? "" : `, ${dayText(ictDay(from))}`;
  return `not measured from ${ictClock(from)}${day}`;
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

/** The folds that can still grow: the oldest one of each product, where the day was not read to its end. */
export function openFolds<T extends { store_id: string; sku_id: string }>(folds: EventFold<T>[], partly: boolean): Set<EventFold<T>> {
  return new Set(partly ? new Map(folds.map((f) => [`${f.head.store_id}|${f.head.sku_id}`, f])).values() : []);
}

/** What a stretch of time brought one product. */
export interface ProductTally {
  skuId: string;
  name: string;
  /** Each kind once, the worst first: ["Low ×3", "Restocked"]. */
  words: string[];
}

/** One line for every product that changed, what is missing first: "Slide Hot & Spicy 160g", ["Low ×9"]. */
export function tallies(items: Pick<ApiShelfEvent, "sku_id" | "sku_name" | "type">[]): ProductTally[] {
  const types = Object.keys(WORDS) as ApiShelfEvent["type"][];
  const by = new Map<string, { name: string; n: number[] }>();
  for (const { sku_id, sku_name, type } of items) {
    const own = by.get(sku_id) ?? { name: sku_name, n: types.map(() => 0) };
    own.n[types.indexOf(type)] += 1;
    by.set(sku_id, own);
  }
  return [...by]
    .sort(([, a], [, b]) => types.reduce((order, _, i) => order || b.n[i] - a.n[i], 0) || a.name.localeCompare(b.name))
    .map(([skuId, { name, n }]) => ({
      skuId,
      name,
      words: types.flatMap((type, i) => (n[i] === 0 ? [] : [n[i] === 1 ? WORDS[type] : `${WORDS[type]} ×${n[i]}`])),
    }));
}

type Shown = Pick<ShelfNowRow, "skuId" | "status" | "units">;
type Moved = Pick<ApiShelfEvent, "sku_id" | "store_id" | "at" | "type" | "level_after" | "after_gap">;

/** The newest change of a product, from events newest first; null without one, and where several stores make its number. */
function lastChange(skuId: string, items: Moved[]): Moved | null {
  const own = items.filter((e) => e.sku_id === skuId);
  return own.length > 0 && own.every((e) => e.store_id === own[0].store_id) ? own[0] : null;
}

/**
 * When a product ran out or went low: "ran out 06:35", or "found empty 06:35" when nobody measured just before. It speaks of
 * the moment, never of the time since. null unless its newest change is of the very day of the last reading and led to the
 * number on the shelf: one unit more or less makes no change, and what happened on a day nobody measured is not known.
 */
export function momentText(row: Shown, items: Moved[], lastReading: string | null, now: Date): string | null {
  const last = lastChange(row.skuId, items);
  if (!last || !lastReading || last.level_after !== row.units) return null;
  const at = bucketIso(last.at);
  if (at.slice(0, 10) !== lastReading.slice(0, 10)) return null;
  const words =
    row.status === "OOS" && last.type === "OOS"
      ? ["ran out", "found empty"]
      : row.status === "LOW" && last.type === "LOW_STOCK"
        ? ["went low", "found low"]
        : null;
  return words && `${words[last.after_gap ? 1 : 0]} ${timeText(at, now)}`;
}

/** The number on the shelf where it is another than the one a product's newest change led to: one unit more or less
 * is not a change of its own. null for older changes, and while the camera does not see the product. */
export function unitsSince(change: Moved, row: Shown | null, items: Moved[]): number | null {
  if (!row || row.status === "NOT_IN_VIEW" || row.units === change.level_after) return null;
  return lastChange(row.skuId, items)?.at === change.at ? row.units : null;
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
