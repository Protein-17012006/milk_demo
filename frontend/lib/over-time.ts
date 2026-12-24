// The Dashboard's "Over time" block in words: the periods on offer, its four figures, and what it says when a period
// has nothing to draw. The numbers are GET /kpi's; a number the backend did not count is a dash, never a 0.

import type { ApiKpiResponse } from "./api-types";
import { ictDay, timeText } from "./time.ts";

export const PERIODS: { days: number; label: string }[] = [
  { days: 1, label: "Today" },
  { days: 7, label: "Last 7 days" },
  { days: 14, label: "Last 14 days" },
  { days: 90, label: "Last 90 days" },
];
export const DEFAULT_DAYS = 14;

/** What a list follows, where the two boxes that choose it are out of sight: "Last 14 days", "Last 14 days, Milk". */
export const choiceText = (days: number, category: string): string =>
  [PERIODS.find((p) => p.days === days)?.label ?? `Last ${days} days`, category].filter(Boolean).join(", ");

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

/** A change of a share in percentage points: "+4.2 pts"; "" without both values. */
function pointsText(current: number | null | undefined, previous: number | null | undefined): string {
  if (current == null || previous == null) return "";
  const pts = (current - previous) * 100;
  return `${pts < 0 ? "−" : "+"}${Math.abs(pts).toFixed(1)} pts vs before`;
}

export function periodFigures(kpi: ApiKpiResponse | null, days: number): PeriodFigure[] {
  void days; // the answer is already of that period: no figure is worked out from its length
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
      "How often a product on the plan had at least 1 unit, in opening hours.",
      osa?.value == null ? null : `${Math.round(osa.value * 1000) / 10}%`,
      "",
      pointsText(osa?.value, osa?.previous)
    ),
    figure(
      "oos",
      "Times out of stock",
      "How many times a product on the plan ran out.",
      period?.oos_started == null ? null : num(period.oos_started)
    ),
    figure(
      "restock_volume",
      "Restocked",
      "Units put back on the shelf, for each day that was measured.",
      rate === null ? null : num(rate),
      "units a day",
      before == null ? "" : `vs ${num(before)} before`
    ),
    figure(
      "total_stock",
      "Units on the shelf",
      "All products on the plan together, at an average reading.",
      period?.avg_units == null ? null : num(period.avg_units),
      "on average"
    ),
  ];
}

const nothingCounted = (kpi: ApiKpiResponse | null) => kpi?.osa?.blocked_reason === "no_checks";

/** Whether the chart has a line to draw. */
export const hasLine = (rows: { value: number | null }[], kpi: ApiKpiResponse | null): boolean =>
  !nothingCounted(kpi) && rows.some((r) => r.value !== null);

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
  noHours(kpi) || nothingCounted(kpi) ? emptyPeriodText(kpi, days, lastReading, now) : "No change in this period.";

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
