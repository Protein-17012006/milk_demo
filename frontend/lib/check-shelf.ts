// "Check the shelf": the count of a product is 0, but after it had been counted out the camera saw it again. A pack that
// lies on its side does that: the model finds it in one photo and not in the next, so the count, the middle of three
// photos, stays at 0. The page then must not say as a fact that it ran out. Both facts are the API's: the change that
// counted it out, and capture_timestamp of GET /products, the last photo in which the product was found.

import type { ApiDisplayStatus, ApiProduct, ApiShelfEvent } from "./api-types";
import { newestDisplay, openMinutes } from "./reading-line.ts";
import { bucketIso, timeText } from "./time.ts";

/** Two empty checks, five minutes each, count a product out: only a photo after both is a new sight of it. */
const COUNTED_OUT_MS = 10 * 60_000;
/** The camera saw it at most this many opening minutes before the last reading: as long as a reading counts as new. */
const LATELY_MINUTES = 30;

export interface SeenAgain {
  /** When it was counted out, ISO in UTC+7. */
  outAt: string;
  /** The last photo in which the camera found it. */
  seenAt: string;
}

/** Whether a product at 0 is one to check. changes: newest first, as the API sends them. null without the facts: it is
 * then out of stock, as the backend says. */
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
  return ago <= LATELY_MINUTES ? { outAt, seenAt: product.capture_timestamp } : null;
}

/** "Counted 0 since 06:35, but the camera saw it at 16:35": both facts, and somebody has to look. */
export const checkText = ({ outAt, seenAt }: SeenAgain, now: Date): string => `Counted 0 since ${timeText(outAt, now)}, but the camera saw it at ${timeText(seenAt, now)}`;
