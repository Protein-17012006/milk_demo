// The words and the small day columns of the groups the lost units fall into. Spec 2026-12-25-model-page-design, 3.3.

import type { ApiLostGroup, ApiModelDay } from "./api-types";
import { MODEL_RULES, shortName, type SkuNames } from "./model-page.ts";
import { dayText } from "./time.ts";

const count = (n: number): string => n.toLocaleString("en-US");

const ZONE_TITLES: Record<string, string> = {
  back: "Back row",
  lower: "Lower shelf",
  front: "Front row",
  something_else: "Called something else",
};

/** "Back row"; a product not counted all day is named with its day. among: the products the short name must not hit. */
export function groupTitle(group: ApiLostGroup, names: SkuNames, among: string[] = []): string {
  if (!group.sku) return ZONE_TITLES[group.key] ?? group.key;
  const days = group.zero_days ?? [];
  const when = days.length === 1 ? `, ${dayText(days[0])}` : days.length > 1 ? `, ${days.length} days` : "";
  return `${shortName(group.sku, names, among)}${when}`;
}

/** How many of 100 units this group lost. */
export const groupBig = (group: ApiLostGroup): string => (group.lost > 0 && group.per_100 < 0.5 ? "<1" : String(Math.round(group.per_100)));

const places = (n: number): string => `at ${count(n)} ${n === 1 ? "place" : "places"}`;

const dayBefore = (day: string): string => new Date(Date.parse(day) - 86_400_000).toISOString().slice(0, 10);

/** long: the whole sentence, with its denominator; short: the line of a narrow screen. */
export function groupText(group: ApiLostGroup): { long: string; short: string } {
  const of = `${count(group.lost)} of ${count(group.of)}`;
  if (group.key === "something_else") {
    const parts = group.by_time ? [group.by_time.before_17, group.by_time.from_17] : [];
    const split = parts.every(([, judged]) => judged > 0) && parts.length
      ? ` ${count(parts[0][0])} of ${count(parts[0][1])} before 17:00, ${count(parts[1][0])} of ${count(parts[1][1])} after.`
      : "";
    return { long: `${of} units, ${places(group.places)}.${split}`, short: `${of} called something else` };
  }
  const zero = group.zero_days ?? [];
  if (!group.sku || zero.length === 0) return { long: `${of} units missed, ${places(group.places)}.`, short: `${of} units missed` };
  const [lost, there] = zero.reduce(([a, b], day) => [a + (group.by_day[day]?.[0] ?? 0), b + (group.by_day[day]?.[1] ?? 0)], [0, 0]);
  const short = `${count(lost)} of ${count(there)} units missed`;
  const seen = `${count(there - lost)} of ${count(there)} seen`;
  if (zero.length > 1) return { long: `${seen} on ${zero.length} days.`, short };
  // the group's photos are those of this day only when nothing of the product was lost on another one
  const where = group.lost === lost ? `in ${count(group.photos)} photos` : `on ${dayText(zero[0])}`;
  const earlier = Object.keys(group.by_day)
    .filter((day) => day < zero[0] && group.by_day[day][1] > 0)
    .sort()
    .at(-1);
  let before = "";
  if (earlier) {
    const [was, of_] = group.by_day[earlier];
    const when = earlier === dayBefore(zero[0]) ? "The day before" : `On ${dayText(earlier)}`;
    before = ` ${when}, ${count(of_ - was)} of ${count(of_)}.`;
  }
  return { long: `${seen} ${where}.${before}`, short };
}

/** Under the photo of a group: when it was taken, and in how many photos with the unit it went wrong. */
export function captionText(group: ApiLostGroup): string | null {
  const picture = group.picture;
  if (!picture) return null;
  const when = `${dayText(picture.taken_at)} ${picture.taken_at.slice(11, 16)}.`;
  const { lost_in: lost, there_in: there } = picture;
  // the longer words get the shorter end: a caption has two lines
  if (group.key === "something_else") return `${when} Called something else in ${lost} of ${there} ${there === 1 ? "photo" : "photos"} with it.`;
  // part of them: said of this group alone, or it reads as if the other photos had counted the unit
  if (lost !== there) return `${when} Missed here in ${lost} of the ${there} photos with it.`;
  return `${when} Missed in ${there === 1 ? "the 1 photo" : `all ${there} photos`} where it was there.`;
}

export interface DayColumn {
  day: string;
  lost: number;
  of: number;
  /** none: the group had no unit that day. */
  kind: "none" | "pale" | "full";
  /** Percent of the column; 0 when nothing was lost. */
  height: number;
  text: string;
}

export function dayColumns(group: ApiLostGroup): DayColumn[] {
  return Object.keys(group.by_day)
    .sort()
    .map((day) => {
      const [lost, of] = group.by_day[day] as [number, number];
      return {
        day,
        lost,
        of,
        kind: !of ? "none" : of < MODEL_RULES.fewUnits ? "pale" : "full",
        height: of && lost ? Math.max(6, Math.round((lost / of) * 10_000) / 100) : 0,
        text: of ? `${lost} of ${of}` : "none there",
      };
    });
}

export const seeText = (group: ApiLostGroup): string =>
  group.sku ? "See the photos" : group.places === 1 ? "See the place" : `See the ${group.places} places`;

/** The products whose short names must stay apart: those the page lists. */
export const listedSkus = (products: { sku: string }[] | null, days: ApiModelDay[]): string[] =>
  products ? products.map((p) => p.sku) : [...new Set(days.flatMap((d) => Object.keys(d.by_product ?? {})))];
