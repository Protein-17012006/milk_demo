// The words of the two windows that open from "What changed": the days of "All changes", and why a photo can show
// another number than the change it belongs to.

import type { ApiEventPhotos, ApiShelfEvent } from "./api-types";
import { count } from "./format.ts";
import { bucketIso, dayText, ictDay } from "./time.ts";

const DAY_MS = 86_400_000;

/** "Today, 18 Dec", "Yesterday, 17 Dec", "16 Dec". day: "2026-12-18". */
export function dayHeading(day: string, now: Date): string {
  const name = day === ictDay(now) ? "Today, " : day === ictDay(new Date(now.getTime() - DAY_MS)) ? "Yesterday, " : "";
  return name + dayText(day);
}

/** The time of day of a change: "15:15". Its day stands above it. */
export const clockOf = (e: Pick<ApiShelfEvent, "at">): string => bucketIso(e.at).slice(11, 16);

/** "9 times from 07:50" for a change that came back on the same day; null for a single one. cut: older changes of the
 * day are not loaded, so it can be more. */
export function timesText(fold: { earlier: Pick<ApiShelfEvent, "at">[] }, cut: boolean): string | null {
  const first = fold.earlier.at(-1);
  if (!first) return null;
  const n = fold.earlier.length + 1;
  return cut ? `at least ${n} times` : `${n} times from ${clockOf(first)}`;
}

/** Beside the day: "23 changes", or that this is not all of the day. one: "change", "alert". */
export const dayCount = (n: number, one: string, cut: boolean): string => (cut ? `${count(n, one)} so far · Load more for the rest` : count(n, one));

/** Said where the outlines in a photo and the number of the page can differ. */
export const PHOTO_DIFFERS = "The page shows the middle of the last three photos, so a number there can differ from this photo.";

/** Whether a photo of the change shows another number of units than the change says. */
export function photosDiffer(e: Partial<Pick<ApiShelfEvent, "level_before" | "level_after">>, p: ApiEventPhotos | undefined): boolean {
  const differs = (url?: string | null, boxes?: unknown[], level?: number) => Boolean(url) && boxes !== undefined && level !== undefined && boxes.length !== level;
  return differs(p?.before_url, p?.before_boxes, e.level_before) || differs(p?.after_url, p?.after_boxes, e.level_after);
}
