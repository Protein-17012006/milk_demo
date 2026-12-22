"use client";

// "Over time": the period and category on show, its four figures, and the line of the one that is open. Draws a
// heading row and a card into the Dashboard's grid, so that "What changed" stands level with the card.

import React, { useState } from "react";
import type { ApiKpiResponse, createApiClient } from "@/lib/api";
import { emptyPeriodText, hasLine, measuredText, PERIODS, periodFigures, type PeriodTab } from "@/lib/over-time";
import { trendRows } from "@/lib/trend-rows";
import { useRead, type Read } from "@/lib/use-read";
import { Card } from "@/components/ui/Card";
import { Select } from "@/components/ui/Field";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton, SkeletonChart } from "@/components/ui/Skeleton";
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
    <>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 xl:col-span-12">
        <h2 className="mr-1 text-title font-medium tracking-[-0.01em] text-[var(--text-primary)]">Over time</h2>
        {/* a phone: the two boxes take a line of their own, under the title and how much was measured */}
        <div className="flex gap-3 max-sm:order-1 max-sm:basis-full">
          <Select
            label="Period"
            className="w-[160px] max-sm:w-auto max-sm:flex-1"
            value={String(days)}
            onChange={(v) => onDays(Number(v))}
            options={PERIODS.map((p) => ({ value: String(p.days), label: p.label }))}
          />
          <Select
            label="Category"
            className="w-[170px] max-sm:w-auto max-sm:flex-1"
            value={category}
            onChange={onCategory}
            options={[{ value: "", label: "All categories" }, ...categories.map((c) => ({ value: c, label: c }))]}
          />
        </div>
        {measured && (
          <p data-measured className="ml-auto text-note text-[var(--text-muted)]">
            {measured}
          </p>
        )}
      </div>

      {/* as high as "What changed" beside it: the chart takes what is left */}
      <Card className="flex min-w-0 flex-col xl:col-span-8 [&>div]:flex [&>div]:flex-1 [&>div]:flex-col">
        <div className="flex flex-1 flex-col gap-3">
          {kpi.failed && !kpi.data && <LoadFailed what="The numbers" onRetry={kpi.reload} busy={kpi.busy} />}
          <div role="tablist" aria-label="Figures of the period" className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {figures.map((f) => (
              <button
                key={f.tab}
                type="button"
                role="tab"
                aria-selected={tab === f.tab}
                data-kpi={f.tab}
                data-kpi-value={loading ? undefined : f.value}
                onClick={() => setTab(f.tab)}
                className={`flex cursor-pointer flex-col items-start justify-start rounded-xl border px-3 py-2.5 text-left transition-colors ${
                  tab === f.tab
                    ? "border-[var(--text-primary)] bg-[var(--surface-subtle)]"
                    : "border-[var(--border-subtle)] hover:bg-[var(--surface-subtle)]"
                }`}
              >
                <span className="text-note text-[var(--text-secondary)]">{f.label}</span>
                {loading ? (
                  <Skeleton className="mt-1.5 h-[28px] w-16" />
                ) : (
                  <span className="text-number font-medium text-[var(--text-primary)]">{f.value}</span>
                )}
                {!loading && (f.unit || f.change) && (
                  <span className="text-note text-[var(--text-muted)]">{[f.unit, f.change].filter(Boolean).join(" · ")}</span>
                )}
              </button>
            ))}
          </div>

          <div role="tabpanel" className="flex flex-1 flex-col gap-3">
            <p data-trend-explainer className="text-body text-[var(--text-secondary)]">
              {open.explain}
            </p>
            <div className="relative min-h-[260px] flex-1">
              {trend.failed && !rows ? (
                <LoadFailed what="The chart" onRetry={trend.reload} busy={trend.busy} />
              ) : !rows || loading ? (
                // the numbers say whether anything was counted: no line of zeros before they are in
                <SkeletonChart heightClass="h-[260px]" />
              ) : hasLine(rows, kpi.data ?? null) ? (
                <TrendChart rows={rows} name={open.label} unit={unit} />
              ) : (
                <div className="absolute inset-0 flex items-center justify-center rounded-xl border border-dashed border-[var(--border-strong)] px-6 text-center">
                  <p data-period-empty className="max-w-[360px] text-body text-[var(--text-muted)]">
                    {emptyPeriodText(kpi.data ?? null, days, lastReading, now)}
                  </p>
                </div>
              )}
            </div>
          </div>
        </div>
      </Card>
    </>
  );
}
