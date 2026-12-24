// The two day columns of the Dashboard's shelf: which days they are, and what each says of one product. A cell has at most
// two things, the worst first; the hours, the numbers and the photos are in the window the column's heading opens.

import type { ApiShelfEvent } from "./api-types";
import { isDoubted, type SeenAgain } from "./check-shelf.ts";
import { stripSlots } from "./day-strip.ts";
import { DEFAULT_DAYS } from "./over-time.ts";
import { dayHeading } from "./photo-days.ts";

export interface ShelfDay {
  /** "2026-12-18" */
  key: string;
  /** "Today, 18 Dec", "17 Dec" */
  heading: string;
  /** Whether anybody measured that day; undefined when that could not be read. */
  measured: boolean | undefined;
  /** Not all of its changes are read. */
  partly: boolean;
}

const DAY_MS = 86_400_000;

/** The day of the last reading and the calendar day before it, as far as they are among the last 14 days: older ones
 * have no changes here. readBack: the day the changes were read back to, while there are older ones. */
export function shelfDays(lastReading: string | null, now: Date, measured: (key: string) => boolean | undefined, readBack: string | null): ShelfDay[] {
  if (!lastReading) return [];
  const last = lastReading.slice(0, 10);
  const known = new Set(stripSlots(DEFAULT_DAYS, now).map((s) => s.key));
  if (!known.has(last)) return [];
  const before = new Date(Date.parse(last) - DAY_MS).toISOString().slice(0, 10);
  return [last, before]
    .filter((key) => known.has(key))
    .map((key) => ({
      key,
      heading: dayHeading(key, now),
      measured: key === last || measured(key), // the book of a day follows its last reading by a few minutes
      partly: readBack !== null && key <= readBack,
    }));
}

/** Worst first. */
const KINDS: [ApiShelfEvent["type"] | "DOUBTED", string][] = [
  ["OOS", "Out of stock"],
  ["DOUBTED", "Counted 0"], // the camera saw it again since: the row says "Check the shelf"
  ["LOW_STOCK", "Low"],
  ["DEPLETED", "Count fell"], // "Dropped" was read as goods that fell off the shelf
  ["RESTOCKED", "Restocked"],
];

const often = (n: number, partly: boolean): string => (n === 1 ? "" : `${partly ? " at least" : ""} ${n === 2 ? "twice" : `${n} times`}`);

type Change = Pick<ApiShelfEvent, "type" | "at">;

/** One product's changes of one day, newest first: "Low 15:15", "Low 4 times", "Low 3 times, restocked". Of three kinds it
 * names the worst and the newest. again: what the camera saw of the product after it had been counted out. */
export function dayWords(items: Change[], partly = false, again?: SeenAgain | null): string {
  const kindOf = (e: Change) => (isDoubted(e, again) ? "DOUBTED" : e.type);
  const kinds = KINDS.flatMap(([type, word]) => {
    const n = items.filter((e) => kindOf(e) === type).length;
    return n > 0 ? [{ type, word, n }] : [];
  });
  if (items.length === 1 && kinds.length === 1) return `${kinds[0].word} ${kinds[0].type === "DOUBTED" ? "at " : ""}${items[0].at.slice(9, 11)}:${items[0].at.slice(11, 13)}`; // "Counted 0 06:35" reads as one number
  const newest = kinds.findIndex((k) => items.length > 0 && k.type === kindOf(items[0]));
  const named = kinds.filter((_, i) => i === 0 || i === Math.max(1, newest));
  const said = named.map(({ word, n }, i) => (i === 0 ? word : word.toLowerCase()) + often(n, partly));
  return [...said, ...(kinds.length > 2 ? ["and more"] : [])].join(", ");
}

/** What stands in the cell; null for an empty one, and then the heading says why. awaySince: since when the product's place
 * is not in the camera's view. */
export function dayCell(items: Change[], day: ShelfDay, awaySince?: string | null, again?: SeenAgain | null): { words: string; quiet: boolean } | null {
  if (items.length > 0) return { words: dayWords(items, day.partly, again), quiet: false };
  if (day.partly || day.measured === false) return null;
  if (awaySince && awaySince.slice(0, 10) <= day.key) return { words: "Not in view", quiet: true };
  return { words: day.measured ? "No change" : "No change read", quiet: true };
}
