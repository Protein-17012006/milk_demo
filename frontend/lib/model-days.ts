// What the "Day by day" list of the Model page shows and says: its rows and the lines between them, a day's units and
// bar, what stood out, and the words of an opened day. Spec 2026-12-25-model-page-design, 3.4.

import type { ApiModelDay, ApiModelDisplay, ApiProductCounts, ApiStoodOut } from "./api-types";
import { MODEL_RULES, productName, sampleOf, shortName, type SkuNames } from "./model-page.ts";
import { openMinutes } from "./reading-line.ts";
import { dayText, ictClock, ictDay, timeText } from "./time.ts";

export const DAY_ROWS = 9;

export const rowKey = (day: { day: string; version: string }): string => `${day.day} ${day.version}`;

export type DayItem =
  | { kind: "day"; day: ApiModelDay; saidByLine: boolean }
  | { kind: "split"; key: string; text: string };

/** "New version live from 11:40, 10 Dec"; `newer` is the oldest row of the version above the line. */
function splitText(newer: ApiModelDay): string {
  const sign = newer.stood_out.find((s) => s.kind === "new_version");
  const at = sign?.kind === "new_version" ? sign.at : null;
  return `New version live from ${at ? `${at.slice(11, 16)}, ${dayText(at)}` : dayText(newer.day)}`;
}

/** The rows, newest first: nine of them until `all`, with a line wherever the version under it is another one.
 * saidByLine: the line right under this row says that its version went live. */
export function dayList(days: ApiModelDay[], all: boolean): DayItem[] {
  const shown = all ? days : days.slice(0, DAY_ROWS);
  return shown.flatMap((day, i): DayItem[] => {
    const under = shown[i + 1];
    const last = Boolean(under) && under.version !== day.version;
    const row: DayItem = { kind: "day", day, saidByLine: last };
    return last ? [row, { kind: "split", key: `split ${rowKey(day)}`, text: splitText(day) }] : [row];
  });
}

/** The line above the list while the camera is off: from the day after the newest photo. */
export function noPhotosRow(display: ApiModelDisplay | null, now: string): { label: string; text: string } | null {
  const photo = display?.updated_at ?? display?.last_visible_at;
  if (!display || !photo) return null;
  const today = new Date(now);
  if (ictDay(new Date(photo)) >= ictDay(today)) return null;
  // opening time without a photo: before the shop opens nothing is missing yet
  if (openMinutes(new Date(photo), today, display.open_time, display.close_time) <= 30) return null;
  const next = new Date(Date.parse(`${photo.slice(0, 10)}T00:00:00Z`) + 86_400_000).toISOString();
  return { label: `${dayText(next)} on`, text: `No photos since ${timeText(photo, today)}` };
}

const MINUTE = 60_000;

/** Is the reading of `at` ("11:55") the one of this moment, in an open shop? */
function isNow(at: string, display: ApiModelDisplay | null, now: string): boolean {
  if (!display?.last_visible_at) return false;
  const seen = Date.parse(display.last_visible_at);
  const moment = new Date(now);
  const clock = ictClock(moment);
  const { open_time: open, close_time: close } = display;
  if (open && close && open < close && (clock < open || clock >= close)) return false;
  if (moment.getTime() - seen > 15 * MINUTE) return false;
  // a newer photo that does not show the shelf: the reading is no longer the latest
  if (display.updated_at && Date.parse(display.updated_at) - seen > 2 * MINUTE) return false;
  const behind = seen - Date.parse(`${display.last_visible_at.slice(0, 10)}T${at}:00+07:00`);
  return behind >= 0 && behind <= 10 * MINUTE;
}

export interface UnitsCell {
  n: number;
  unit: "unit" | "units";
  /** "" for a past day; "now", or "at 21:00" for today's last reading that saw the shelf. */
  after: string;
}

/** The number beside a day's line; null when it is not known. */
export function unitsCell(day: ApiModelDay, display: ApiModelDisplay | null, now: string): UnitsCell | null {
  // today's row of an older version has no last reading of its own
  const value = day.today && day.last_units !== undefined ? day.last_units : day.units_middle_hour;
  if (value === null || value === undefined) return null;
  const n = Math.round(value);
  const at = day.today ? day.last_units_at : null;
  const after = !at ? "" : isNow(at, display, now) ? "now" : `at ${at}`;
  return { n, unit: n === 1 ? "unit" : "units", after };
}

export type BarCell =
  | { kind: "bar"; parts: [number, number, number]; pale: boolean }
  | { kind: "count"; text: string }
  | { kind: "none"; text: string };

const NO_SCORE: Record<ApiModelDay["state"], string> = {
  scored: "no score",
  not_labelled: "not labelled yet",
  not_marked: "missed units were not marked",
  no_goods: "no goods in the labelled photos",
};

const sample = (day: ApiModelDay) => sampleOf({ of: day.of ?? 0, photos: day.photos_with_goods ?? undefined });

export function barCell(day: ApiModelDay): BarCell {
  if (day.state !== "scored" || !day.of || !day.of_100 || day.right === null) return { kind: "none", text: NO_SCORE[day.state] };
  if (day.of < MODEL_RULES.fewUnits) return { kind: "count", text: `${day.right} of ${day.of}` };
  return { kind: "bar", parts: day.of_100, pale: sample(day) === "pale" };
}

/** The size of a small sample, for the days whose bar is pale. */
export function sizeNote(day: ApiModelDay): string | null {
  const cell = barCell(day);
  return cell.kind === "bar" && cell.pale
    ? `${(day.of as number).toLocaleString("en-US")} units, ${day.photos_with_goods} ${day.photos_with_goods === 1 ? "photo" : "photos"}.`
    : null;
}

/** The full name of a product; a long one is written short when that cannot be taken for another product of `among`. */
export function dayProductName(sku: string, names: SkuNames, among: string[]): string {
  const full = productName(sku, names);
  return full.length <= 30 ? full : shortName(sku, names, among);
}

const whole = (n: number) => Math.round(n);

function labelsOfFall(shelf: [number, number] | null): string {
  if (!shelf) return "";
  const [before, during] = shelf;
  return during <= before * 0.75
    ? " Labels: the shelf had less."
    : ` Labels: ${before} units on the shelf before, ${during} after.`;
}

/** "What stood out" of a day, one sentence a thing, all from the data. */
export function stoodOutText(day: ApiModelDay, names: SkuNames, among: string[]): string[] {
  const name = (sku: string) => dayProductName(sku, names, among);
  const pulls = day.stood_out.find((s): s is Extract<ApiStoodOut, { kind: "product_pulls" }> => s.kind === "product_pulls");
  const gone = day.stood_out.some((s) => s.kind === "product_gone" && s.sku === pulls?.sku);
  return day.stood_out.flatMap((s): string[] => {
    switch (s.kind) {
      case "new_version":
        return [s.at ? `New version live from ${s.at.slice(11, 16)}.` : "New version live."];
      case "product_gone": {
        const without = pulls?.sku === s.sku ? ` Without it the day is ${whole(pulls.without)} right.` : "";
        return [`${name(s.sku)}: seen in ${s.today[0]} of ${s.today[1]} checks, ${s.yesterday[0]} of ${s.yesterday[1]} the day before.${without}`];
      }
      case "fell": {
        const back = s.back ? `, back at ${s.back}` : "";
        return [`Units per photo fell from ${whole(s.from)} to ${whole(s.to)} at ${s.at}${back}.${labelsOfFall(s.on_the_shelf)}`];
      }
      default:
        return gone ? [] : [`Without ${name(s.sku)} the day is ${whole(s.without)} right.`];
    }
  });
}

export function productRows(day: ApiModelDay): (ApiProductCounts & { sku: string })[] {
  return Object.entries(day.by_product)
    .map(([sku, counts]) => ({ sku, ...counts }))
    .sort((a, b) => b.missed - a.missed || b.of - a.of);
}

export const readingsText = (day: ApiModelDay): string =>
  day.readings > 0
    ? `${day.shelf_in_view} of ${day.readings} readings saw the shelf`
    : "How many readings saw the shelf is not known.";

const photos = (n: number) => `${n} ${n === 1 ? "photo" : "photos"}`;

/** Who labelled the day's photos, and what became of those that are not in its numbers. */
export function labelledText(day: ApiModelDay): string[] {
  if (day.photos === 0) return ["No photo of this day is labelled yet."];
  if (day.state === "no_goods") return [`No goods in ${day.photos === 1 ? "this photo" : `these ${day.photos} photos`}.`];
  const { agent = 0, person = 0 } = day.labelled_by;
  const rest = Math.max(day.photos - agent - person - day.photos_not_marked, 0);
  const goods = rest > 0 ? " with goods" : "";
  const by: string[] = [];
  if (agent) by.push(`${photos(agent)}${goods} labelled by an AI agent`);
  if (person) by.push(`${agent ? person : `${photos(person)}${goods} labelled`} by a person`);
  const out = by.length ? [`${by.join(", ")}.`] : [];
  if (day.photos_not_marked > 0) {
    const which = by.length ? `${day.photos_not_marked} more ${day.photos_not_marked === 1 ? "photo" : "photos"}` : day.photos_not_marked === 1 ? "this photo" : `these ${photos(day.photos_not_marked)}`;
    out.push(`Missed units were not marked in ${which}.`);
  }
  if (rest > 0) out.push(`${rest} more ${rest === 1 ? "photo has" : "photos have"} no goods.`);
  return out;
}
