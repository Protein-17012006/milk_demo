// What the question strip of the Model page says and draws: a sentence for each of the three rules, the words under its
// two photos, the part of them to show, and the lines of units of the two days. Spec 2026-12-25-model-page-design, 3.2.

import type { ApiCheckView, ApiModelPage, ApiQuestion } from "./api-types";
import { productName, type SkuNames } from "./model-page.ts";
import type { LinePoint, Spot } from "./model-picture.ts";
import { dayText, ictDay } from "./time.ts";

export const QUESTION_TAIL = "Sold out, or not seen? Only the photos can tell.";

/** lead: the product's name, set apart at the front of the sentence. */
export function questionText(question: ApiQuestion, names: SkuNames): { lead: string | null; rest: string } {
  switch (question.rule) {
    case "fell_by_half":
      return {
        lead: null,
        rest: `Units per photo fell from ${Math.round(question.from)} to ${Math.round(question.to)} at ${question.at} and have stayed there. The shelf is still in the photo.`,
      };
    case "nothing_on_the_shelf":
      return { lead: null, rest: `No unit has been counted since ${question.at}. The shelf is still in the photo.` };
    case "product_gone":
      return {
        lead: productName(question.sku, names),
        rest: ` was there in ${question.yesterday[0]} of ${question.yesterday[1]} checks yesterday, and in ${question.today[0]} of ${question.today[1]} today.`,
      };
  }
}

/** "06:50, 2 units"; a photo of another day than today says which. */
export function captionText(view: ApiCheckView, now: string): string {
  const day = view.taken_at.slice(0, 10) === ictDay(new Date(now)) ? "" : `, ${dayText(view.taken_at)}`;
  return `${view.taken_at.slice(11, 16)}${day}, ${view.units} ${view.units === 1 ? "unit" : "units"}`;
}

/** The corners of every frame of both photos, so that both are cut to the same part. */
export const boxSpots = (views: (ApiCheckView | null)[]): Spot[] =>
  views.flatMap((view) => (view?.boxes ?? []).flatMap(([x, y, w, h]) => [{ x, y }, { x: x + w, y: y + h }]));

export interface LineDay {
  day: string;
  title: string;
  points: LinePoint[];
}

const minutes = (at: string) => Number(at.slice(0, 2)) * 60 + Number(at.slice(3, 5));
const clock = (total: number) => `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;

/** Each day of the readings on the same five-minute steps of the opening hours, so that the lines can be compared. */
export function lineDays(readings: ApiModelPage["readings"], now: string, open: string | null, close: string | null): LineDay[] {
  if (!readings) return [];
  const today = ictDay(new Date(now));
  const yesterday = ictDay(new Date(Date.parse(now) - 86_400_000));
  const [from, to] = [minutes(open ?? "06:00"), minutes(close ?? "22:00")];
  return Object.keys(readings)
    .sort()
    .map((day) => {
      const read = new Map(readings[day].map(([at, value]) => [minutes(at) - (minutes(at) % 5), value]));
      const points = Array.from({ length: Math.max(Math.ceil((to - from) / 5), 0) }, (_, i) => ({
        at: clock(from + i * 5),
        value: read.get(from + i * 5) ?? null,
      }));
      const word = day === today ? "Today, " : day === yesterday ? "Yesterday, " : "";
      return { day, title: word + dayText(day), points };
    });
}

/** One scale for both lines, with room over the highest point for its height to be read. */
export const lineTop = (days: LineDay[]): number =>
  Math.max(5, Math.ceil(Math.max(0, ...days.flatMap((d) => d.points.map((p) => p.value ?? 0))) * 1.2));
