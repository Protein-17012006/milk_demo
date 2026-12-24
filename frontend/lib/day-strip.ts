// The Dashboard's day book as places: one for every day of the period, or for every hour of today. Which places there
// are, which one a change belongs to, and how far back the changes were read.
// The places come from the calendar, not from the answer, so a day nobody measured keeps its place and stays empty.

import { dayText, ictClock, ictDay } from "./time.ts";

const DAY_MS = 86_400_000;

export interface Slot {
  /** `t` of the trend's point: "2026-12-18", or "20261218-16" for an hour of today. */
  key: string;
  /** "18 Dec", or "16:00". */
  name: string;
  /** In a sentence: "on 18 Dec", "from 16:00 to 17:00". */
  span: string;
  /** Today, or the hour that runs now. */
  current: boolean;
  /** An hour of today that has not begun: neither measured nor missed. */
  ahead: boolean;
}

const two = (n: number) => String(n).padStart(2, "0");

const daySlot = (key: string, today: string): Slot => ({ key, name: dayText(key), span: `on ${dayText(key)}`, current: key === today, ahead: false });

/** The places of a period, oldest first. days 1: the 24 hours of today. */
export function stripSlots(days: number, now: Date): Slot[] {
  const today = ictDay(now);
  if (days === 1) {
    const hour = Number(ictClock(now).slice(0, 2));
    return Array.from({ length: 24 }, (_, h) => ({
      key: `${today.replaceAll("-", "")}-${two(h)}`,
      name: `${two(h)}:00`,
      span: `from ${two(h)}:00 to ${two(h + 1)}:00`,
      current: h === hour,
      ahead: h > hour,
    }));
  }
  const last = Date.parse(today); // a calendar day as midnight UTC: no clock moves it
  return Array.from({ length: days }, (_, i) => daySlot(new Date(last - (days - 1 - i) * DAY_MS).toISOString().slice(0, 10), today));
}

/** The place of a change; at: a bucket of the backend, "20261218-1515". */
export const changeSlot = (at: string, days: number): string =>
  days === 1 ? at.slice(0, 11) : `${at.slice(0, 4)}-${at.slice(4, 6)}-${at.slice(6, 8)}`;

/** While the API holds more: the place the oldest change read so far is in. That place may lack some of its changes,
 * and those before it lack all of them. null when everything was read. */
export function readBackTo(items: { at: string }[], more: boolean, days: number): string | null {
  if (!more || items.length === 0) return null;
  return items.map((e) => changeSlot(e.at, days)).reduce((a, b) => (a < b ? a : b));
}

/** "Today, 18 Dec", "Yesterday, 17 Dec", or "18 Dec". key: "2026-12-18". */
export function dayHeading(key: string, now: Date): string {
  const back = (Date.parse(ictDay(now)) - Date.parse(key)) / DAY_MS;
  return `${back === 0 ? "Today, " : back === 1 ? "Yesterday, " : ""}${dayText(key)}`;
}
