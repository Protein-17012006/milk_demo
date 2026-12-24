// The whole period under the shelf: one sentence from GET /kpi, and, opened, how often each product ran out, counted in the
// changes of GET /shelf-events. The sentence gives the dates it compares with and leaves better or worse to the reader.

import type { ApiKpiResponse, ApiShelfEvent } from "./api-types";
import { emptyPeriodText, nothingMeasured, PERIODS, pointsText, previousText, shareText } from "./over-time.ts";
import { bucketIso, dayText } from "./time.ts";

export interface PeriodLine {
  /** "Last 14 days"; "" where the sentence names the period itself. */
  period: string;
  text: string;
}

const times = (n: number): string => (n === 1 ? "once" : n === 2 ? "twice" : `${n.toLocaleString("en-US")} times`);

export function periodLine(kpi: ApiKpiResponse, { days, category }: { days: number; category: string }, lastReading: string | null, now: Date): PeriodLine {
  const name = PERIODS.find((p) => p.days === days)?.label ?? `Last ${days} days`;
  const of = category ? `${category}, ${name.toLowerCase()}` : name;
  if (nothingMeasured(kpi)) {
    const why = emptyPeriodText(kpi, days, lastReading, now);
    return category ? { period: of, text: why[0].toLowerCase() + why.slice(1) } : { period: "", text: why };
  }

  const measured = kpi.restock_rate?.measured_days;
  const period = days === 1 ? `${of} so far` : measured !== undefined && measured < days ? `${of}, measured on ${measured}` : of;
  const { value = null, previous = null } = kpi.osa ?? {};
  const out = kpi.period?.oos_started ?? null;
  const share =
    value === null
      ? "how often products were in stock is not known."
      : previous === null
        ? `in stock ${shareText(value)} of opening hours. No number for ${previousText(days, now)} to compare with.`
        : `in stock ${shareText(value)} of opening hours, ${pointsText(value, previous)} ${previousText(days, now)}.`;
  return { period, text: [share, out === null ? "" : out === 0 ? "Nothing ran out." : `Ran out ${times(out)}.`].filter(Boolean).join(" ") };
}

export interface ProductTimes {
  skuId: string;
  name: string;
  /** Times it ran out, times it went low. */
  out: number;
  low: number;
}

/** How often each product that changed ran out and went low, the worst first. */
export function productTally(items: Pick<ApiShelfEvent, "sku_id" | "sku_name" | "type">[]): { rows: ProductTimes[]; out: number; low: number } {
  const by = new Map<string, ProductTimes>();
  for (const { sku_id: skuId, sku_name: name, type } of items) {
    const own = by.get(skuId) ?? { skuId, name, out: 0, low: 0 };
    if (type === "OOS") own.out += 1;
    if (type === "LOW_STOCK") own.low += 1;
    by.set(skuId, own);
  }
  const rows = [...by.values()].sort((a, b) => b.out - a.out || b.low - a.low || a.name.localeCompare(b.name));
  return { rows, out: rows.reduce((n, r) => n + r.out, 0), low: rows.reduce((n, r) => n + r.low, 0) };
}

/** Why the table is not the whole story; null when it is. figure: "Times out of stock" as the backend counts it. */
export function tableNote({ complete, out, oldest }: { complete: boolean; out: number; oldest: string | null }, figure: number | null): string | null {
  if (!complete) return `Not all changes are read${oldest ? `: this table goes back to ${dayText(bucketIso(oldest))}` : ""}.`;
  return figure === null || figure === out ? null : `The changes add up to ${times(out)}, the figure below says ${figure.toLocaleString("en-US")}.`;
}
