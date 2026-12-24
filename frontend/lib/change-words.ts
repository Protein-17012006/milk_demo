// The changes of the shelf as the windows say them: one change in a sentence, one product's day in a few words, and the
// stretch nobody measured. The numbers of a change stand beside its words as "3 → 2", so the words do not repeat them.

import type { ApiShelfEvent } from "./api-types";
import { isDoubted, type SeenAgain } from "./check-shelf.ts";
import { bucketIso, dayText, ictClock, ictDay } from "./time.ts";

type Kind = ApiShelfEvent["type"];
/** The worst first. */
const KINDS: Kind[] = ["OOS", "LOW_STOCK", "DEPLETED", "RESTOCKED"];
// "Dropped" alone was read as goods that fell off the shelf
const WORDS: Record<Kind, string> = { OOS: "Out of stock", LOW_STOCK: "Low", DEPLETED: "Count fell", RESTOCKED: "Restocked" };
const DOUBTED = "Counted 0";

/** "7 h 35 min", "35 min", "2 h". */
export function minutesText(minutes: number): string {
  const [h, min] = [Math.floor(minutes / 60), minutes % 60];
  return [h > 0 && `${h} h`, (min > 0 || h === 0) && `${min} min`].filter(Boolean).join(" ");
}

/** One change beside its two numbers: "Low", "Out of stock", "Fell by 3", "Restocked after 7 h 35 min out of stock". again:
 * what the camera saw of the product after it had been counted out. */
export function changeWords(e: Pick<ApiShelfEvent, "type" | "at" | "delta" | "duration_min">, again?: SeenAgain | null): string {
  if (isDoubted(e, again)) return DOUBTED;
  if (e.type === "DEPLETED") return `Fell by ${Math.abs(e.delta)}`;
  // the field is left out when the restock ended no out-of-stock
  if (e.type === "RESTOCKED" && typeof e.duration_min === "number") return `Restocked after ${minutesText(e.duration_min)} out of stock`;
  return WORDS[e.type];
}

/** The same alone, over the photos: "Fell from 9 to 6". The numbers of the other kinds stand under the photos. */
export const changeTitle = (e: Pick<ApiShelfEvent, "type" | "at" | "delta" | "duration_min" | "level_after"> & { level_before?: number }, again?: SeenAgain | null): string =>
  e.type === "DEPLETED" && e.level_before !== undefined ? `Fell from ${e.level_before} to ${e.level_after}` : changeWords(e, again);

const often = (n: number, atLeast: boolean): string => (atLeast ? ` at least ${n === 1 ? "once" : `${n} times`}` : n === 1 ? "" : n === 2 ? " twice" : ` ${n} times`);

/** Every kind of change once, the worst first: "Low 3 times, restocked twice". partly: the day is not read to its end. */
export function kindsText(items: Pick<ApiShelfEvent, "type" | "at">[], partly = false, again?: SeenAgain | null): string {
  const doubted = items.some((e) => isDoubted(e, again));
  const kinds = KINDS.flatMap((kind) => {
    const n = items.filter((e) => e.type === kind && !isDoubted(e, again)).length;
    const words = n === 0 ? [] : [WORDS[kind].toLowerCase() + often(n, partly)];
    return kind === "OOS" && doubted ? [...words, DOUBTED.toLowerCase()] : words;
  });
  const text = kinds.join(", ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** What a day brought one product. */
export interface ProductDay<T> {
  /** One product in one store. */
  id: string;
  /** Newest first, as they came. */
  items: T[];
}

/** The changes of a day by product: the ones that ran out first, then the ones most often low. */
export function productDays<T extends Pick<ApiShelfEvent, "sku_id" | "sku_name" | "store_id" | "type">>(items: T[]): ProductDay<T>[] {
  const by = new Map<string, T[]>();
  for (const e of items) by.set(`${e.store_id}|${e.sku_id}`, [...(by.get(`${e.store_id}|${e.sku_id}`) ?? []), e]);
  const times = (own: T[], kind: Kind) => own.filter((e) => e.type === kind).length;
  return [...by]
    .map(([id, own]) => ({ id, items: own }))
    .sort((a, b) => KINDS.reduce((order, kind) => order || times(b.items, kind) - times(a.items, kind), 0) || a.items[0].sku_name.localeCompare(b.items[0].sku_name));
}

type Gap = Pick<ApiShelfEvent, "after_gap" | "gap_from" | "gap_to">;

/** "The shelf was not measured from 20:55, 17 Dec to 06:35.", once for each stretch the changes of a day came after.
 * From the end of the last check before it (a check lasts 5 minutes) to the start of the first one after. */
export function gapTexts(items: Gap[]): string[] {
  const texts = items.flatMap((e) => {
    if (!e.after_gap || !e.gap_from || !e.gap_to) return [];
    const from = new Date(Date.parse(bucketIso(e.gap_from)) + 5 * 60_000);
    const to = bucketIso(e.gap_to);
    const day = ictDay(from) === to.slice(0, 10) ? "" : `, ${dayText(ictDay(from))}`;
    return [`The shelf was not measured from ${ictClock(from)}${day} to ${to.slice(11, 16)}.`];
  });
  return [...new Set(texts)];
}
