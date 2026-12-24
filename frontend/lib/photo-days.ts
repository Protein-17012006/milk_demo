// The words of the windows that show changes and their photos: the days of "All changes", when a photo was taken, how many
// units it shows, and why that can be another number than the one the page counted.

import type { ApiEventPhotos, ApiShelfEvent } from "./api-types";
import { bucketIso, dayText, ictDay, timeText } from "./time.ts";

const DAY_MS = 86_400_000;

/** The calendar day some days after (or before) another: "2026-12-17", 1 is "2026-12-18". */
export const dayFrom = (day: string, step: number): string => new Date(Date.parse(day) + step * DAY_MS).toISOString().slice(0, 10);

/** "Today, 18 Dec", "Yesterday, 17 Dec", "16 Dec". day: "2026-12-18". */
export function dayHeading(day: string, now: Date): string {
  const today = ictDay(now);
  return (day === today ? "Today, " : day === dayFrom(today, -1) ? "Yesterday, " : "") + dayText(day);
}

type At = Pick<ApiShelfEvent, "at">;

/** The day of a change: "2026-12-17". */
export const dayOf = (e: At): string => bucketIso(e.at).slice(0, 10);

/** The time of day of a change: "15:15". Its day stands above it. */
export const clockOf = (e: At): string => bucketIso(e.at).slice(11, 16);

/** The oldest and the newest day a list of changes can be asked for. more: older changes are not read yet, so one can go
 * on back. asked: a day the window was opened at, which counts whatever the list holds. */
export function dayRange(items: At[], more: boolean, asked: string | null, now: Date): { first: string | null; last: string } {
  const days = [...items.map(dayOf), ...(asked ? [asked] : [])];
  const today = ictDay(now);
  return { first: more ? null : days.reduce((a, b) => (a < b ? a : b), today), last: days.reduce((a, b) => (a > b ? a : b), today) };
}

/** Whether every change of a day is among those read: the oldest day read so far may lack some, those before it all. */
export const wholeDay = (day: string, items: At[], more: boolean): boolean => !more || (items.length > 0 && day > dayOf(items[items.length - 1]));

/** In place of a day's changes. measured: whether anybody looked at the shelf that day; undefined when that is not known,
 * and then nothing is claimed about the shelf. kind: only the alerts, or only the restocks, are on show. */
export function noChangeOn(day: string, measured: boolean | undefined, kind: "all" | "alerts" | "restocked", now: Date): string {
  if (measured === false) return `The shelf was not measured on ${dayText(day)}.`;
  const none = { all: "No change", alerts: "No alert", restocked: "No restock" }[kind];
  if (measured === undefined) return `${none} was read on ${dayText(day)}.`;
  return `${none} on ${dayText(day)}${day === ictDay(now) ? " so far" : ""}.`;
}

/** Under the two photos of a change. The API gives the time of the change, not of the photo before it: that one was taken
 * at some moment before the change, or before the stretch nobody measured. */
export function photoTimes(e: Pick<ApiShelfEvent, "at" | "after_gap" | "gap_from">, now: Date): { before: string; after: string } {
  const at = bucketIso(e.at);
  const gap = e.after_gap && e.gap_from ? Date.parse(bucketIso(e.gap_from)) + 5 * 60_000 : null; // a check lasts 5 minutes
  const seen = gap === null ? at : new Date(gap + 7 * 3_600_000).toISOString();
  return { before: `Before ${timeText(seen, now)}`, after: `After ${timeText(at, now)}` };
}

/** Said where a photo and the number of the page can differ. */
export const PHOTO_DIFFERS = "A count comes from three photos, so one photo can show more or fewer.";

/** "The camera counted 3, then 2.", and why a photo above it says something else; null when an older backend gives no numbers. */
export function countedText(e: Partial<Pick<ApiShelfEvent, "level_before" | "level_after">>, p: ApiEventPhotos | undefined): string | null {
  if (e.level_before === undefined || e.level_after === undefined) return null;
  const counted = `The camera counted ${e.level_before}, then ${e.level_after}.`;
  return photosDiffer(e, p) ? `${counted} ${PHOTO_DIFFERS}` : counted;
}

/** Whether a photo of the change shows another number of units than the change says. */
export function photosDiffer(e: Partial<Pick<ApiShelfEvent, "level_before" | "level_after">>, p: ApiEventPhotos | undefined): boolean {
  const differs = (url?: string | null, boxes?: unknown[], level?: number) => Boolean(url) && boxes !== undefined && level !== undefined && boxes.length !== level;
  return differs(p?.before_url, p?.before_boxes, e.level_before) || differs(p?.after_url, p?.after_boxes, e.level_after);
}

/** Under a photo: "Camera found: 2". The number is the camera's, not the answer. */
export const IN_PHOTO = "Camera found:";
