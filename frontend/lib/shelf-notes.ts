// The small line under a product's name on the drawn shelf: one sentence, only what was measured, and only where a product
// is short. Without a fact there is no line. And the sentence above a shelf whose numbers are old.

import type { ApiShelfEvent, ReliabilityBadge } from "./api-types";
import { count } from "./format.ts";
import { reliabilityLine } from "./reliability-ui.ts";
import { notInViewText, type ShelfNowRow } from "./shelf-now.ts";
import { bucketIso, dayText, ictDay } from "./time.ts";

const DAY_MS = 86_400_000;
const BUCKET_MS = 5 * 60_000;
/** A product that is back stays on Home this long. */
const BACK_MS = 30 * 60_000;
/** Up to this many units a product counts as low (backend/shelf.py). */
const LOW_UNITS = 2;

type Row = Pick<ShelfNowRow, "skuId" | "status" | "units" | "notInView" | "check">;
type Change = Pick<ApiShelfEvent, "sku_id" | "store_id" | "type" | "at" | "level_after"> & Partial<Pick<ApiShelfEvent, "level_before" | "after_gap" | "gap_from">>;

const clock = (iso: string) => iso.slice(11, 16);

/** "" today, " yesterday", " on 17 Dec". */
function dayOf(iso: string, now: Date): string {
  const back = Math.round((Date.parse(ictDay(now)) - Date.parse(iso.slice(0, 10))) / DAY_MS);
  return back === 0 ? "" : back === 1 ? " yesterday" : ` on ${dayText(iso)}`;
}

/** The newest change of a product, from changes newest first; null where several stores make its number. */
function lastChange(skuId: string, changes: Change[]): Change | null {
  const own = changes.filter((e) => e.sku_id === skuId);
  return own.length > 0 && own.every((e) => e.store_id === own[0].store_id) ? own[0] : null;
}

/** The line of a product that is short: "Ran out at 14:05", "4 at 20:55 yesterday, 0 at 06:35". The last two only when the
 * newest change is of the very day of the last reading and led to the number on the shelf: what happened on a day nobody
 * measured is not known, and one unit more or less makes no change. */
export function shelfNote(row: Row, changes: Change[], lastReading: string | null, now: Date): string | null {
  if (row.notInView) return notInViewText(row.notInView, now).replace(/^./, (c) => c.toUpperCase());
  if (row.check) {
    const words = `ounted 0 since ${clock(row.check.outAt)}, but the camera saw it at ${clock(row.check.seenAt)}`;
    return row.check.seenAt.slice(0, 10) === ictDay(now) ? `C${words}` : `${dayText(row.check.seenAt)}: c${words}`;
  }
  const last = lastChange(row.skuId, changes);
  if (!last || !lastReading || last.level_after !== row.units) return null;
  if (!(row.status === "OOS" && last.type === "OOS") && !(row.status === "LOW" && last.type === "LOW_STOCK")) return null;
  const at = bucketIso(last.at);
  if (at.slice(0, 10) !== lastReading.slice(0, 10)) return null;
  const then = `${clock(at)}${dayOf(at, now)}`;
  if (!last.after_gap) return `${row.status === "OOS" ? "Ran out" : "Went low"} at ${then}`;
  if (!last.gap_from || typeof last.level_before !== "number") return null;
  // the end of the last check before the gap
  const from = new Date(Date.parse(bucketIso(last.gap_from)) + BUCKET_MS + 7 * 3_600_000).toISOString();
  const day = from.slice(0, 10) === at.slice(0, 10) ? "" : dayOf(from, now);
  return `${last.level_before} at ${clock(from)}${day}, ${last.level_after} at ${then}`;
}

/** "Restocked 16:45, now 4": a product that was short and came back in the last half hour. Somebody who has just filled the
 * shelf looks for it. */
export function restockedText(row: Pick<Row, "skuId" | "status" | "units">, changes: Change[], now: Date): string | null {
  const last = lastChange(row.skuId, changes);
  if (row.status !== "IN_STOCK" || last?.type !== "RESTOCKED" || (last.level_before ?? Infinity) > LOW_UNITS) return null;
  const at = bucketIso(last.at);
  return now.getTime() - Date.parse(at) <= BACK_MS ? `Restocked ${clock(at)}, now ${row.units}` : null;
}

/** Above a shelf whose reading is old. at: the last reading, ISO in UTC+7. */
export function oldNumbersText(at: string | null, now: Date): string | null {
  if (!at) return null;
  const days = Math.round((Date.parse(ictDay(now)) - Date.parse(at.slice(0, 10))) / DAY_MS);
  const minutes = Math.max(1, Math.floor((now.getTime() - Date.parse(at)) / 60_000));
  const long = days > 1 ? `for ${days} days` : days === 1 ? "since yesterday" : `for ${minutes < 60 ? count(minutes, "minute") : count(Math.floor(minutes / 60), "hour")}`;
  return `No new reading ${long}. These are the last numbers.`;
}

/** "Count reliability: low": people read "Reliability" as that of the goods. */
export const reliabilityNote = (badge: ReliabilityBadge): string => `Count reliability: ${reliabilityLine(badge).split(": ")[1]}`;
