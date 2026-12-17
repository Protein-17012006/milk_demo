"use client";

import React, { useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Box, CircleDollarSign, Repeat } from "lucide-react";
import type { ApiTrendPoint } from "@/lib/api";
import { trendRows } from "@/lib/trend-rows";
import { SkeletonChart } from "@/components/ui/Skeleton";

// The model's accuracy by day is a number for the team: it is on the Model page ("By day"), not here.
export type TrendTab = "total_stock" | "oos" | "restock_volume";

const METRIC_TABS: {
  key: TrendTab;
  label: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
  explain: string;
  unit?: string;
}[] = [
  {
    key: "total_stock",
    label: "Total Stock Units",
    icon: Box,
    explain: "Average units of the store's expected SKUs on the shelf per check, opening hours only.",
  },
  {
    key: "oos",
    label: "Out-of-Stock (OOS)",
    icon: CircleDollarSign,
    explain: "Times an expected SKU ran out: 0 units for two checks in a row (10 minutes).",
  },
  {
    key: "restock_volume",
    label: "Restock Volume",
    icon: Repeat,
    explain: "Units put back on the shelf: rises of 2 or more that held for two checks in a row.",
  },
];

interface TrendsInsightsChartProps {
  /** Points per tab from GET /reports/trends; null while signed out or loading. */
  trends: Record<TrendTab, ApiTrendPoint[] | null>;
  /** Why the shelf tabs have no numbers (for example, no opening hours yet); null when they can have numbers. */
  blockedText: string | null;
  loading?: boolean;
}

export function TrendsInsightsChart({ trends, blockedText, loading = false }: TrendsInsightsChartProps) {
  const [active, setActive] = useState<TrendTab>("total_stock");
  const tab = METRIC_TABS.find((t) => t.key === active) ?? METRIC_TABS[0];
  const points = trends[active];
  const rows = trendRows(points ?? [], tab.unit);
  const hasData = rows.some((r) => r.value !== null);
  const emptyText =
    points === null
      ? "Trends appear once your account is approved."
      : (blockedText ?? "Nothing counted in this period yet.");

  return (
    <div className="flex h-[440px] flex-col rounded-2xl border border-[var(--border-subtle)] bg-[var(--canvas-bg)] p-5">
      <h2 className="text-[15px] font-medium tracking-[-0.01em] text-[var(--text-primary)]">Trends &amp; Insights</h2>

      <div className="mt-3.5 inline-flex w-fit max-w-full flex-wrap items-center gap-1 rounded-full border border-[var(--border-subtle)] bg-[var(--surface-subtle)] p-1">
        {METRIC_TABS.map((t) => {
          const Icon = t.icon;
          const isActive = active === t.key;
          return (
            <button
              key={t.key}
              type="button"
              aria-pressed={isActive}
              onClick={() => setActive(t.key)}
              className={`flex items-center gap-1.5 rounded-full px-3 py-1 text-[12px] transition-colors cursor-pointer ${
                isActive
                  ? "bg-[var(--surface-elevated)] font-medium text-[var(--text-primary)] shadow-[0_1px_2px_rgba(0,0,0,0.06)]"
                  : "bg-transparent font-normal text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              }`}
            >
              <Icon className="h-[13px] w-[13px] shrink-0" strokeWidth={1.7} />
              <span className="whitespace-nowrap">{t.label}</span>
            </button>
          );
        })}
      </div>

      <p data-trend-explainer className="mt-2.5 max-w-[78ch] text-[12px] leading-[1.5] text-[var(--text-secondary)]">
        {tab.explain}
      </p>

      {loading ? (
        <div className="mt-3 min-h-0 w-full flex-1">
          <SkeletonChart heightClass="h-full" variant="area" />
        </div>
      ) : hasData ? (
        <div className="mt-3 min-h-0 w-full flex-1">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={rows} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
              <CartesianGrid stroke="var(--border-subtle)" strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="label"
                tick={{ fontSize: 11, fill: "var(--text-muted)" }}
                axisLine={{ stroke: "var(--border-subtle)" }}
                tickLine={false}
                minTickGap={20}
              />
              <YAxis
                tick={{ fontSize: 11, fill: "var(--text-muted)" }}
                axisLine={false}
                tickLine={false}
                unit={tab.unit}
                width={44}
                domain={tab.unit === "%" ? [0, 100] : [0, "auto"]}
              />
              <Tooltip
                formatter={(v) => (typeof v === "number" ? `${v}${tab.unit ?? ""}` : "—")}
                contentStyle={{
                  background: "var(--surface-elevated)",
                  border: "1px solid var(--border-subtle)",
                  borderRadius: "10px",
                  color: "var(--text-primary)",
                  fontSize: "12px",
                }}
                labelStyle={{ color: "var(--text-secondary)", marginBottom: "2px" }}
                itemStyle={{ color: "var(--text-primary)" }}
              />
              <Line
                type="monotone"
                dataKey="value"
                name={tab.label}
                stroke="var(--cta-bg)"
                strokeWidth={2}
                dot={{ r: 2.5, fill: "var(--cta-bg)", strokeWidth: 0 }}
                activeDot={{ r: 4, fill: "var(--cta-bg)", stroke: "var(--canvas-bg)", strokeWidth: 2 }}
                isAnimationActive={false}
                connectNulls={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <div className="mt-3 flex min-h-0 w-full flex-1 items-center justify-center rounded-xl border border-dashed border-[var(--border-strong)] px-6 text-center">
          <p className="max-w-[360px] text-[12.5px] leading-[1.5] text-[var(--text-muted)]">{emptyText}</p>
        </div>
      )}
    </div>
  );
}
