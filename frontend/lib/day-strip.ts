// The Dashboard's day book as places: one for every day of the period, or for every hour of today. Which places there
// are, which changes belong to each, how far back the changes were read, and what a place without a change says.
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

/** The place of a reading; at: ISO in UTC+7. */
export const readingSlot = (at: string, days: number): string =>
  days === 1 ? `${at.slice(0, 10).replaceAll("-", "")}-${at.slice(11, 13)}` : at.slice(0, 10);

/** The changes of every place, in the order they came. */
export function changesBySlot<T extends { at: string }>(items: T[], days: number): Map<string, T[]> {
  const bySlot = new Map<string, T[]>();
  for (const item of items) {
    const key = changeSlot(item.at, days);
    const there = bySlot.get(key);
    if (there) there.push(item);
    else bySlot.set(key, [item]);
  }
  return bySlot;
}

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

/** In place of a list without a change. measured: whether anybody looked there; undefined when that is not known (the
 * day book is on its way, or could not be read), and then nothing is claimed about the shelf. */
export function quietText(slot: Slot, measured: boolean | undefined, category = ""): string {
  if (slot.ahead) return `${slot.name} is still to come.`;
  if (measured === false) return category ? `${category} was not measured ${slot.span}.` : `The shelf was not measured ${slot.span}.`;
  const kind = category ? ` in ${category}` : "";
  if (measured === undefined) return `No change${kind} was read ${slot.span}.`;
  return `No change${kind} ${slot.span}${slot.current ? " so far" : ""}.`;
}

interface Keyed {
  store_id: string;
  event_key: string;
}
const place = (e: Keyed) => `${e.event_key}|${e.store_id}`;

export interface ChangePages<T> {
  /** Newest first, each once. */
  items: T[];
  /** Where to read on; null when nothing older is left. */
  cursor: string | null;
}

/**
 * The newest page of the changes joined with the older ones read before it. What the newest page covers is taken from
 * it alone: a change can be gone, because a new shelf plan works the last days out again. Where the two no longer
 * touch, the older ones are left out, so no hole looks like a quiet day.
 */
export function joinPages<T extends Keyed>(newest: ChangePages<T>, kept: ChangePages<T> | undefined): ChangePages<T> {
  const last = newest.items.at(-1);
  if (!kept || !newest.cursor || !last || !kept.items[0] || place(kept.items[0]) < place(last)) return newest;
  return { items: [...newest.items, ...kept.items.filter((e) => place(e) < place(last))], cursor: kept.cursor };
}
