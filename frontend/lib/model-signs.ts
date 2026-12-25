// "Signs that need no labels" (spec 2026-12-25-model-page-design, 3.7): the newest day beside the usual level of the
// same hours, as GET /model/page sends them, and when the part stands open by itself.
// Imports are relative so Node can run the unit tests without the Next.js path aliases.
import type { ApiSigns } from "./api-types";
import { count } from "./format.ts";
import { dateRange } from "./model-page.ts";
import { dayText, ictClock, ictDay } from "./time.ts";

export const SIGNS_END = "None of these can see a missed unit. Only labelled photos can.";

export function signsTitle(signs: ApiSigns | null): string {
  const title = "Signs that need no labels";
  if (!signs) return title;
  return signs.today ? `${title}: today so far` : `${title}: nothing new since ${dayText(signs.day)}`;
}

export interface SignRow {
  label: string;
  value: string;
  usual: string;
}

export interface SignsView {
  /** The heading of the newest day's column. */
  now: string;
  /** The heading of the usual level's column, with its days. */
  usual: string;
  rows: SignRow[];
}

const UNKNOWN = "not known";
const number = (n: number): string => n.toLocaleString("en-US", { maximumFractionDigits: 1 });
const span = ([low, high]: [number, number]): string => (low === high ? number(low) : `${number(low)}–${number(high)}`);

/** days: the page's days, whose first hour is the hour the shelf's day begins. */
export function signsView(signs: ApiSigns, days: { units_by_hour: Record<string, number | null> }[]): SignsView {
  const hours = days.flatMap((d) => Object.keys(d.units_by_hour).map(Number));
  const until = hours.length
    ? `${String(Math.min(...hours)).padStart(2, "0")}:00 to ${signs.until}`
    : `up to ${signs.until}`;
  const [seen, checks] = signs.shelf_in_view.value;
  const usualSeen = signs.shelf_in_view.usual;
  const units = signs.units_per_photo;
  return {
    now: signs.today ? "Today so far" : dayText(signs.day),
    usual: signs.usual_from && signs.usual_to ? `Usual, ${dateRange(signs.usual_from, signs.usual_to)}` : "Usual",
    rows: [
      {
        label: `Shelf in view, ${until}`,
        value: checks ? `${number(seen)} of ${count(checks, "check")}` : UNKNOWN,
        usual: usualSeen ? `${span(usualSeen)} checks` : UNKNOWN,
      },
      {
        label: "Units per photo",
        value: units.value === null ? UNKNOWN : number(units.value),
        usual: units.usual ? span(units.usual) : UNKNOWN,
      },
    ],
  };
}

/** Open while the camera counts, and in the evening of a day it had readings on. */
export function signsOpen(
  counting: boolean,
  page: { now: string; display: { last_visible_at: string | null; close_time: string | null } | null }
): boolean {
  if (counting) return true;
  const { last_visible_at: last, close_time: close } = page.display ?? {};
  if (!last || !close) return false;
  const now = new Date(page.now);
  return ictDay(now) === last.slice(0, 10) && ictClock(now) >= close;
}
