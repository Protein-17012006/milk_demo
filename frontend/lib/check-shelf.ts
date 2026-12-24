// "Check the shelf": the count of a product is 0, but after it had been counted out the camera saw it again. A pack that
// lies on its side does that: the model finds it in one photo and not in the next, so the count, the middle of three
// photos, stays at 0. The page then must not say as a fact that it ran out. Both facts are the API's: the change that
// counted it out, and capture_timestamp of GET /products, the last photo in which the product was found. The label stands
// for half an hour after that photo; the sentence about the photo stays for the rest of the day.

import type { ApiDisplayStatus, ApiProduct, ApiShelfEvent } from "./api-types";
import { newestDisplay, openMinutes } from "./reading-line.ts";
import { bucketIso, dayText, ictDay } from "./time.ts";

/** Two empty checks, five minutes each, count a product out: only a photo after both is a new sight of it. */
const COUNTED_OUT_MS = 10 * 60_000;
/** The label stands while the camera saw it at most this many opening minutes before the last reading. Longer, and it would
 * hide the products that did run out: one can read as another now and then (34,940 photos of 22 Nov to 18 Dec 2026). */
const LATELY_MINUTES = 30;

export interface SeenAgain {
  /** When it was counted out, ISO in UTC+7. */
  outAt: string;
  /** The last photo in which the camera found it. */
  seenAt: string;
  /** Short before the last reading: the page says "Check the shelf". Otherwise it is out of stock, and only the sentence is
   * told. */
  lately: boolean;
}

/** What the camera saw of a product after it had been counted out, on the day of the last reading. changes: newest first,
 * as the API sends them. null without the facts: it is then out of stock, as the backend says. */
export function seenAgain(
  product: Pick<ApiProduct, "sku_id" | "stock_status" | "capture_timestamp">,
  changes: Pick<ApiShelfEvent, "sku_id" | "store_id" | "type" | "at">[],
  displays: ApiDisplayStatus[] | undefined
): SeenAgain | null {
  const camera = newestDisplay(displays ?? []);
  if (product.stock_status !== "OOS" || !product.capture_timestamp || !camera?.last_visible_at) return null;
  const own = changes.filter((c) => c.sku_id === product.sku_id);
  const last = own[0];
  if (last?.type !== "OOS" || own.some((c) => c.store_id !== last.store_id)) return null;
  const outAt = bucketIso(last.at);
  const seen = new Date(product.capture_timestamp);
  if (seen.getTime() < Date.parse(outAt) + COUNTED_OUT_MS) return null;
  const ago = openMinutes(seen, new Date(camera.last_visible_at), camera.open_time, camera.close_time);
  const lately = ago <= LATELY_MINUTES;
  const sameDay = ictDay(seen) === ictDay(new Date(camera.last_visible_at));
  return lately || sameDay ? { outAt, seenAt: product.capture_timestamp, lately } : null;
}

/** Under the product's name: "May still be there: the camera saw it at 16:35". Hours after that photo, or on another day,
 * only what the camera saw. */
export function checkText({ seenAt, lately }: SeenAgain, now: Date): string {
  const time = seenAt.slice(11, 16);
  if (seenAt.slice(0, 10) !== ictDay(now)) return `The camera still saw it at ${time} on ${dayText(seenAt)}`;
  return lately ? `May still be there: the camera saw it at ${time}` : `The camera saw it again at ${time}`;
}

/** The change that counted out a product the camera saw again. Its history says "Counted 0" there: "Out of stock" beside
 * "Check the shelf" would be two answers to one question. */
export const isDoubted = (e: Pick<ApiShelfEvent, "type" | "at">, again: SeenAgain | null | undefined): boolean =>
  Boolean(again) && e.type === "OOS" && bucketIso(e.at) === again?.outAt;
