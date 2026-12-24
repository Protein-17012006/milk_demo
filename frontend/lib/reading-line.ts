// When the shelf was last read, and whether that is old: the line under the title of Home, Dashboard and Category,
// and one line per camera in Settings. The four pages say it with these functions, so they cannot disagree.
// The time is last_visible_at of GET /products `displays`: it moves with every reading. `as_of`, the newest stock row,
// stands still while the shelf is empty.

import type { ApiDisplayStatus } from "./api-types";
import { ageText, ictClock, ictDay, timeText } from "./time.ts";

/** Numbers are old after this much opening time without a reading: GAP_MINUTES of backend/shelf.py. */
const OLD_AFTER_MINUTES = 30;
/** Photos still arrive when the newest one is at most this old: the worker takes one every 5 minutes. */
const PHOTO_FRESH_MINUTES = 15;
const DAY_MS = 86_400_000;
const HHMM = /^([01]\d|2[0-3]):[0-5]\d$/;

export interface Reading {
  /** The last reading's time, ISO in UTC+7; null when the shelf was never read. */
  at: string | null;
  old: boolean;
  /** "Last reading 16:40, 18 Dec (5 days ago)" */
  text: string;
  /** "closed until 06:00" or "the photo does not show the shelf"; no other reason is known, so none is given. */
  note: string | null;
}

const minutes = (hhmm: string) => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5));

/** Hours that say when the store is open; missing, malformed or the wrong way round they say nothing. */
const hoursKnown = (open?: string | null, close?: string | null): boolean =>
  HHMM.test(open ?? "") && HHMM.test(close ?? "") && (open as string) < (close as string);

/** Minutes of opening hours between two moments; every minute when the hours are not known. */
export function openMinutes(from: Date, to: Date, open?: string | null, close?: string | null): number {
  if (to <= from) return 0;
  if (!hoursKnown(open, close)) return (to.getTime() - from.getTime()) / 60_000;
  let total = 0;
  for (let day = Date.parse(`${ictDay(from)}T00:00:00+07:00`); day <= to.getTime(); day += DAY_MS) {
    const opens = day + minutes(open as string) * 60_000;
    const closes = day + minutes(close as string) * 60_000;
    total += Math.max(0, Math.min(closes, to.getTime()) - Math.max(opens, from.getTime()));
  }
  return total / 60_000;
}

/** The camera that saw its shelf last. */
export const newestDisplay = (displays: ApiDisplayStatus[]): ApiDisplayStatus | undefined =>
  displays
    .filter((d) => d.last_visible_at)
    .sort((a, b) => Date.parse(b.last_visible_at as string) - Date.parse(a.last_visible_at as string))[0];

/**
 * The last reading of a store (of every store without storeId) from its cameras. asOf stands in when the API sent no
 * camera row; opening hours are then not known.
 */
export function readingOf(
  displays: ApiDisplayStatus[] | undefined,
  now: Date,
  { storeId, asOf }: { storeId?: string; asOf?: string | null } = {}
): Reading {
  const cameras = (displays ?? []).filter((d) => !storeId || d.store_id === storeId);
  const camera = newestDisplay(cameras) ?? cameras[0];
  const at = camera ? camera.last_visible_at : (asOf ?? null);
  const open = camera?.open_time;
  const close = camera?.close_time;

  let note: string | null = null;
  if (hoursKnown(open, close) && (ictClock(now) < (open as string) || ictClock(now) >= (close as string))) {
    note = `closed until ${open}`;
  } else if (cameras.length > 0 && cameras.every((d) => !d.visible && photosArrive(d, now))) {
    note = "the photo does not show the shelf";
  }
  if (!at) return { at: null, old: true, text: "No reading yet", note };
  return {
    at,
    old: openMinutes(new Date(at), now, open, close) > OLD_AFTER_MINUTES,
    text: `Last reading ${timeText(at, now)} (${ageText(at, now)})`,
    note,
  };
}

const photosArrive = (d: ApiDisplayStatus, now: Date): boolean =>
  Boolean(d.updated_at) && now.getTime() - Date.parse(d.updated_at as string) <= PHOTO_FRESH_MINUTES * 60_000;

/** The heading over the numbers: they are of now only while the reading is fresh. */
export const shelfHeading = (old: boolean): "On the shelf now" | "Last seen on the shelf" =>
  old ? "Last seen on the shelf" : "On the shelf now";

/** Settings: "Camera CAM-S01-A: last reading 16:40, 18 Dec (5 days ago)". */
export function cameraText(cameraId: string, display: ApiDisplayStatus | undefined, now: Date): string {
  const { text } = readingOf(display ? [display] : [], now);
  return `Camera ${cameraId}: ${text[0].toLowerCase()}${text.slice(1)}`;
}
