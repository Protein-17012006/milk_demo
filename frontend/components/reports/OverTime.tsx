"use client";

// "Over time": the period and category on show, its four figures, and the day book of the one that is open.

import React, { useState } from "react";
import type { ApiKpiResponse, createApiClient } from "@/lib/api";
import { emptyPeriodText, hasLine, measuredText, PERIODS, periodFigures, type PeriodTab } from "@/lib/over-time";
import { trendRows } from "@/lib/trend-rows";
import { useRead, type Read } from "@/lib/use-read";
import { FOCUS } from "@/components/ui/Button";
import { Select } from "@/components/ui/Field";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { FLAT } from "./ShelfParts";
import { TrendChart } from "./TrendChart";

interface OverTimeProps {
  api: ReturnType<typeof createApiClient>;
  approved: boolean;
  days: number;
  onDays: (days: number) => void;
  /** "" for every category. */
  category: string;
  onCategory: (category: string) => void;
  categories: string[];
  kpi: Read<ApiKpiResponse>;
  stamp: string;
  /** The time of the shelf's last reading, ISO in UTC+7. */
  lastReading: string | null;
  now: Date;
}

export function OverTime({ api, approved, days, onDays, category, onCategory, categories, kpi, stamp, lastReading, now }: OverTimeProps) {
  const [tab, setTab] = useState<PeriodTab>("osa");
  const trend = useRead(approved ? `${tab}|${days}|${category}` : null, stamp, () =>
    api.getTrends(tab, { days, category: category || undefined })
  );

  const figures = periodFigures(kpi.data ?? null, days);
  const open = figures.find((f) => f.tab === tab) ?? figures[0];
  const measured = measuredText(kpi.data ?? null, days);
  const loading = !kpi.data && !kpi.failed;
  const unit = tab === "osa" ? "%" : undefined;
  const rows = trend.data ? trendRows(trend.data.points, unit) : null;

  return (
    <section className="pt-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2.5">
        <h2 className="mr-1 text-number font-semibold tracking-[-0.01em] text-[var(--text-primary)]">Over time</h2>
        {/* a phone: the two boxes take a line of their own, under the title and how much was measured */}
        <div className="flex gap-3 max-sm:order-1 max-sm:basis-full [&_select]:rounded-[3px]! [&_select:focus-visible]:outline-2! [&_select:focus-visible]:outline-solid! [&_select:focus-visible]:outline-offset-2! [&_select:focus-visible]:outline-[var(--focus)]!">
          <Select
            label="Period"
            className="w-[150px] max-sm:w-auto max-sm:flex-1"
            value={String(days)}
            onChange={(v) => onDays(Number(v))}
            options={PERIODS.map((p) => ({ value: String(p.days), label: p.label }))}
          />
          <Select
            label="Category"
            className="w-[160px] max-sm:w-auto max-sm:flex-1"
            value={category}
            onChange={onCategory}
            options={[{ value: "", label: "All categories" }, ...categories.map((c) => ({ value: c, label: c }))]}
          />
        </div>
        {measured && (
          <p data-measured className="ml-auto text-body text-[var(--text-secondary)]">
            {measured}
          </p>
        )}
      </div>

      {kpi.failed && !kpi.data && <LoadFailed what="The numbers" onRetry={kpi.reload} busy={kpi.busy} className={`mt-3 ${FLAT}`} />}
      <div role="group" aria-label="Figures of the period" className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4">
        {figures.map((f) => (
          <button
            key={f.tab}
            type="button"
            aria-pressed={tab === f.tab}
            data-kpi={f.tab}
            data-kpi-value={loading ? undefined : f.value}
            onClick={() => setTab(f.tab)}
            // the open figure stands on a bright line, the others on steel
            className={`flex cursor-pointer flex-col items-start justify-start border-b-[3px] pb-2 text-left transition-colors ${FOCUS} focus-visible:outline-offset-4 ${
              tab === f.tab ? "border-[var(--text-primary)]" : "border-[var(--steel)] hover:border-[var(--field)]"
            }`}
          >
            <span className={`text-body ${tab === f.tab ? "font-semibold text-[var(--text-primary)]" : "text-[var(--text-secondary)]"}`}>{f.label}</span>
            {loading ? <Skeleton className="my-1 h-6 w-16" /> : <span className="text-2xl font-semibold leading-snug text-[var(--text-primary)]">{f.value}</span>}
            {!loading && (f.unit || f.change) && (
              <span className="text-note text-[var(--text-secondary)]">{[f.unit, f.change].filter(Boolean).join(" · ")}</span>
            )}
          </button>
        ))}
      </div>

      <p data-trend-explainer className="mt-3 text-body text-[var(--text-secondary)]">
        {open.explain}
      </p>
      <div className="mt-2 min-h-[218px]">
        {trend.failed && !rows ? (
          <LoadFailed what="The chart" onRetry={trend.reload} busy={trend.busy} className={FLAT} />
        ) : !rows || loading ? (
          // the numbers say whether anything was counted: no line of zeros before they are in
          <Skeleton className="h-[190px] w-full rounded-none!" />
        ) : hasLine(rows, kpi.data ?? null) ? (
          <TrendChart key={`${tab}|${days}|${category}`} rows={rows} name={open.label} unit={unit} />
        ) : (
          // the book of a period nobody measured: no dot, and the broken line at its foot
          <div className="flex h-[120px] items-center justify-center border-b-[1.5px] border-dashed border-[var(--field)] px-6 text-center">
            <p data-period-empty className="max-w-[480px] text-body text-[var(--text-secondary)]">
              {emptyPeriodText(kpi.data ?? null, days, lastReading, now)}
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
