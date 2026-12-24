// The Dashboard's whole period in words: the periods on offer, its four figures, and what it says when a period
// has nothing to draw. The numbers are GET /kpi's; a number the backend did not count is a dash, never a 0.

import type { ApiKpiResponse } from "./api-types";
import { dayText, ictDay, timeText } from "./time.ts";

export const PERIODS: { days: number; label: string }[] = [
  { days: 1, label: "Today" },
  { days: 7, label: "Last 7 days" },
  { days: 14, label: "Last 14 days" },
  { days: 90, label: "Last 90 days" },
];
export const DEFAULT_DAYS = 14;
const LONG_DAYS = 90;

/** The period a page opens with: 14 days, or 90 once the last reading is older than that, for 14 empty days say nothing. */
export const openingDays = (lastReading: string | null, now: Date): number =>
  lastReading && lastReading.slice(0, 10) < ictDay(new Date(now.getTime() - (DEFAULT_DAYS - 1) * 86_400_000)) ? LONG_DAYS : DEFAULT_DAYS;

/** The `metric` of GET /reports/trends. */
export type PeriodTab = "osa" | "oos" | "restock_volume" | "total_stock";

export interface PeriodFigure {
  tab: PeriodTab;
  label: string;
  value: string;
  unit: string;
  change: string;
  explain: string;
}

const NONE = "—";
const DAY_MS = 86_400_000;

const num = (n: number) => n.toLocaleString("en-US");

/** "72.5%" */
export const shareText = (share: number): string => `${Math.round(share * 1000) / 10}%`;

/** A change of a share: "14 points lower than", "the same as". */
export function pointsText(current: number, previous: number): string {
  const points = Math.round(Math.abs(current - previous) * 1000) / 10;
  if (points === 0) return "the same as";
  return `${points} ${points === 1 ? "point" : "points"} ${current < previous ? "lower" : "higher"} than`;
}

/** The dates a period is compared with: "21 Nov to 4 Dec", the same number of days just before it (_windows of the backend). */
export function previousText(days: number, now: Date): string {
  if (days === 1) return "yesterday up to this hour";
  const day = (back: number) => ictDay(new Date(now.getTime() - back * DAY_MS));
  const [from, to] = [day(2 * days - 1), day(days)];
  return from.slice(0, 7) === to.slice(0, 7) ? `${Number(from.slice(8))} to ${dayText(to)}` : `${dayText(from)} to ${dayText(to)}`;
}

export function periodFigures(kpi: ApiKpiResponse | null, days: number, now: Date): PeriodFigure[] {
  const figure = (tab: PeriodTab, label: string, explain: string, value: string | null, unit = "", change = ""): PeriodFigure => ({
    tab,
    label,
    explain,
    value: value ?? NONE,
    unit: value === null ? "" : unit,
    change: value === null ? "" : change,
  });
  // Nothing of this choice was counted: an older backend still sends 0 for some figures.
  const counted = nothingCounted(kpi) ? null : kpi;
  const osa = counted?.osa;
  const restock = counted?.restock_rate;
  const period = counted?.period;
  const rate = restock?.units_per_day ?? null;
  const before = restock?.previous_units_per_day;
  return [
    figure(
      "osa",
      "On-shelf availability",
      "How often a product this store tracks had at least 1 unit, in opening hours.",
      osa?.value == null ? null : shareText(osa.value),
      "",
      osa?.value == null || osa.previous == null ? "" : `${pointsText(osa.value, osa.previous)} ${previousText(days, now)}`
    ),
    figure(
      "oos",
      "Times out of stock",
      "How many times a product this store tracks ran out.",
      period?.oos_started == null ? null : num(period.oos_started)
    ),
    figure(
      "restock_volume",
      "Restocked",
      "Units put back on the shelf, for each day that was measured.",
      rate === null ? null : num(rate),
      "units a day",
      before == null ? "" : `was ${num(before)} ${days === 1 ? "" : "from "}${previousText(days, now)}`
    ),
    figure(
      "total_stock",
      "Units on the shelf",
      "All products this store tracks together, at an average reading.",
      period?.avg_units == null ? null : num(period.avg_units),
      "on average"
    ),
  ];
}

const nothingCounted = (kpi: ApiKpiResponse | null) => kpi?.osa?.blocked_reason === "no_checks";

/** Whether the chart has a line to draw. */
export const hasLine = (rows: { value: number | null }[], kpi: ApiKpiResponse | null): boolean =>
  !nothingCounted(kpi) && rows.some((r) => r.value !== null);

/** Nothing was counted in the period, or it cannot be: emptyPeriodText says why. */
export const nothingMeasured = (kpi: ApiKpiResponse | null): boolean => noHours(kpi) || nothingCounted(kpi);

const noHours = (kpi: ApiKpiResponse | null) =>
  kpi?.osa?.blocked_reason === "no_hours" || kpi?.restock_rate?.blocked_reason === "no_hours";

/** How much of the period the numbers stand on; null when the backend does not say. */
export function measuredText(kpi: ApiKpiResponse | null, days: number): string | null {
  if (!kpi || noHours(kpi)) return null;
  if (days === 1) {
    const c = kpi.coverage;
    return c ? `Measured ${c.measured_hours} of ${c.open_hours} open hours` : null;
  }
  const measured = kpi.restock_rate?.measured_days;
  return measured === undefined ? null : `Measured on ${measured} of ${days} days`;
}

/** In place of a list without a change: an unmeasured period is not one in which nothing changed. */
export const noChangeText = (kpi: ApiKpiResponse | null, days: number, lastReading: string | null, now: Date): string =>
  nothingMeasured(kpi) ? emptyPeriodText(kpi, days, lastReading, now) : "No change in this period.";

/** In place of a chart with no point to draw. lastReading: the time of the shelf's last reading, ISO in UTC+7. */
export function emptyPeriodText(kpi: ApiKpiResponse | null, days: number, lastReading: string | null, now: Date): string {
  if (noHours(kpi)) return "Opening hours are not set, so nothing is measured. An administrator sets them in Settings.";
  // A reading inside the period: the choice (a category, say) has nothing, not the shelf.
  if (lastReading && lastReading.slice(0, 10) >= ictDay(new Date(now.getTime() - (days - 1) * DAY_MS))) {
    return "Nothing was measured for this choice.";
  }
  const none = days === 1 ? "No reading today." : `No reading in the last ${days} days.`;
  return lastReading ? `${none} The last was at ${timeText(lastReading, now)}.` : none;
}
