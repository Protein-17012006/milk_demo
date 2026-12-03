"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowDownRight,
  ArrowUpRight,
  Calendar,
  Check,
  MoreHorizontal,
  Plus,
  RefreshCw,
} from "lucide-react";
import type { ApiKpiResponse, ApiTrendPoint } from "@/lib/api";
import {
  HOME_ANALYTICS_METRICS,
  HOME_ANALYTICS_TIMEFRAMES,
  homeMetricHeadline,
  type HomeAnalyticsMetric,
} from "@/lib/home-ui";
import { blockedText } from "@/lib/shelf-ui";
import { trendRows } from "@/lib/trend-rows";
import { Skeleton, SkeletonChart } from "@/components/ui/Skeleton";

const METRIC_LIST: HomeAnalyticsMetric[] = [
  "total_stock",
  "osa",
  "oos",
  "restock_volume",
];

interface HomeAnalyticsSectionProps {
  isApproved: boolean;
  days: number;
  onDaysChange: (days: number) => void;
  metrics: [HomeAnalyticsMetric, HomeAnalyticsMetric];
  onMetricChange: (slot: 0 | 1, metric: HomeAnalyticsMetric) => void;
  kpi: ApiKpiResponse | null;
  trends: Partial<Record<HomeAnalyticsMetric, ApiTrendPoint[] | null>>;
  loading: boolean;
  onRefresh: () => void;
}

function EmptyWaveChart({
  pillText,
  hintText,
  settingsHref,
}: {
  pillText: string;
  hintText?: string | null;
  settingsHref?: boolean;
}) {
  return (
    <div className="relative flex h-[170px] w-full flex-col items-center justify-center overflow-hidden">
      <svg
        viewBox="0 0 420 120"
        preserveAspectRatio="none"
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 bottom-2 h-[110px] w-full"
      >
        <path
          d="M0,78 C38,44 68,52 104,76 C140,100 172,56 210,36 C248,16 286,74 324,52 C360,32 390,48 420,68 L420,120 L0,120 Z"
          fill="#F9FAFB"
        />
        <path
          d="M0,78 C38,44 68,52 104,76 C140,100 172,56 210,36 C248,16 286,74 324,52 C360,32 390,48 420,68"
          fill="none"
          stroke="#E5E7EB"
          strokeWidth="1.5"
        />
      </svg>
      <span className="relative z-10 rounded-[6px] border border-[#E5E7EB] bg-white/95 px-2.5 py-1 text-[11.5px] font-medium text-[#6B7280] shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
        {pillText}
      </span>
      {hintText && (
        <p className="relative z-10 mt-2 max-w-[260px] text-center text-[11px] text-[#9CA3AF]">
          {hintText}
          {settingsHref && (
            <>
              {" · "}
              <Link
                href="/settings"
                className="font-medium text-[#C2560A] hover:underline"
              >
                Open Settings
              </Link>
            </>
          )}
        </p>
      )}
    </div>
  );
}

function MiniAnalyticsCard({
  slot,
  metric,
  kpi,
  points,
  isApproved,
  loading,
  onSelectMetric,
}: {
  slot: 0 | 1;
  metric: HomeAnalyticsMetric;
  kpi: ApiKpiResponse | null;
  points: ApiTrendPoint[] | null | undefined;
  isApproved: boolean;
  loading: boolean;
  onSelectMetric: (slot: 0 | 1, next: HomeAnalyticsMetric) => void;
}) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!menuOpen) return;
    const handleOutside = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [menuOpen]);

  const meta = HOME_ANALYTICS_METRICS[metric];
  const headline = homeMetricHeadline(metric, kpi, points ?? null);
  const rows = trendRows(points ?? [], meta.unit);
  const hasData = isApproved && rows.some((r) => r.value !== null);
  const blockedReason = kpi?.osa?.blocked_reason ?? null;
  const gradientId = `home-analytics-fill-${slot}-${metric}`;

  return (
    <div className="flex flex-col rounded-[12px] border border-[#E5E7EB] bg-white p-4 shadow-[0_1px_2px_rgba(0,0,0,0.02)]">
      {/* Card Header */}
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-[12.5px] font-medium text-[#4B5563]">
            {meta.title}
          </p>
          <div className="mt-1 flex flex-wrap items-baseline gap-2">
            {loading ? (
              <>
                <Skeleton className="h-[28px] w-[78px]" />
                <Skeleton className="h-[16px] w-[58px] rounded-full" />
              </>
            ) : (
              <>
                <span className="text-[26px] font-semibold tracking-[-0.02em] text-[#111827] leading-tight">
                  {isApproved ? headline.valueText : "—"}
                </span>
                {isApproved && headline.deltaText && (
                  <span
                    className={`inline-flex items-center gap-0.5 text-[12px] font-medium ${
                      headline.deltaTone === "up"
                        ? "text-[#15803D]"
                        : headline.deltaTone === "down"
                          ? "text-[#DC2626]"
                          : "text-[#6B7280]"
                    }`}
                  >
                    {headline.deltaTone === "up" && (
                      <ArrowUpRight className="h-3.5 w-3.5" strokeWidth={2.2} />
                    )}
                    {headline.deltaTone === "down" && (
                      <ArrowDownRight className="h-3.5 w-3.5" strokeWidth={2.2} />
                    )}
                    <span>{headline.deltaText}</span>
                  </span>
                )}
              </>
            )}
          </div>
        </div>

        {/* Card ... Menu */}
        <div ref={menuRef} className="relative">
          <button
            type="button"
            onClick={() => setMenuOpen((prev) => !prev)}
            aria-label={`Options for ${meta.title}`}
            aria-expanded={menuOpen}
            className="flex h-7 w-7 items-center justify-center rounded-[6px] text-[#6B7280] hover:bg-[#F3F4F6] hover:text-[#111827] transition-colors cursor-pointer"
          >
            <MoreHorizontal className="h-4 w-4" />
          </button>
          {menuOpen && (
            <div className="absolute right-0 top-8 z-20 w-[210px] rounded-[10px] border border-[#E5E7EB] bg-white p-1 shadow-[0_8px_22px_rgba(0,0,0,0.08)]">
              <p className="px-2.5 pt-1.5 pb-1 text-[10.5px] font-medium uppercase tracking-wider text-[#9CA3AF]">
                Switch metric
              </p>
              {METRIC_LIST.map((m) => {
                const active = m === metric;
                return (
                  <button
                    key={m}
                    type="button"
                    onClick={() => {
                      onSelectMetric(slot, m);
                      setMenuOpen(false);
                    }}
                    className={`flex w-full items-center justify-between rounded-[7px] px-2.5 py-1.5 text-left text-[12px] transition-colors cursor-pointer ${
                      active
                        ? "bg-[#FFF5EC] font-semibold text-[#EE730A]"
                        : "text-[#111827] hover:bg-[#F7F8FA]"
                    }`}
                  >
                    <span>{HOME_ANALYTICS_METRICS[m].title}</span>
                    {active && <Check className="h-3.5 w-3.5 shrink-0" />}
                  </button>
                );
              })}
              <div className="my-1 border-t border-[#F3F4F6]" />
              <Link
                href="/dashboard"
                onClick={() => setMenuOpen(false)}
                className="block rounded-[7px] px-2.5 py-1.5 text-[12px] font-medium text-[#374151] hover:bg-[#F7F8FA]"
              >
                Open full Dashboard →
              </Link>
            </div>
          )}
        </div>
      </div>

      {/* Chart Area */}
      <div className="mt-3">
        {loading ? (
          <SkeletonChart heightClass="h-[170px]" variant="area" />
        ) : hasData ? (
          <div className="h-[170px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart
                data={rows}
                margin={{ top: 8, right: 4, left: 0, bottom: 0 }}
              >
                <defs>
                  <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={meta.color} stopOpacity={0.14} />
                    <stop offset="100%" stopColor={meta.color} stopOpacity={0.01} />
                  </linearGradient>
                </defs>
                <CartesianGrid
                  vertical={false}
                  stroke="#F3F4F6"
                  strokeDasharray="0"
                />
                <XAxis
                  dataKey="label"
                  axisLine={false}
                  tickLine={false}
                  tick={{ fontSize: 10.5, fill: "#9CA3AF" }}
                  minTickGap={24}
                />
                <YAxis
                  orientation="right"
                  axisLine={false}
                  tickLine={false}
                  width={36}
                  tick={{ fontSize: 10.5, fill: "#9CA3AF" }}
                  unit={meta.unit}
                  domain={meta.unit === "%" ? [0, 100] : [0, "auto"]}
                />
                <Tooltip
                  contentStyle={{
                    borderRadius: "8px",
                    border: "1px solid #E5E7EB",
                    fontSize: "12px",
                    boxShadow: "0 4px 12px rgba(0,0,0,0.08)",
                  }}
                  formatter={(v) =>
                    typeof v === "number" ? `${v}${meta.unit ?? ""}` : "—"
                  }
                />
                <Area
                  type="monotone"
                  dataKey="value"
                  name={meta.title}
                  stroke={meta.color}
                  strokeWidth={1.75}
                  fill={`url(#${gradientId})`}
                  dot={false}
                  activeDot={{ r: 3.5, fill: meta.color }}
                  isAnimationActive={false}
                  connectNulls={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <EmptyWaveChart
            pillText={isApproved ? "No data" : "Appears once your account is approved"}
            hintText={
              isApproved && blockedReason === "no_hours"
                ? blockedText("no_hours")
                : null
            }
            settingsHref={isApproved && blockedReason === "no_hours"}
          />
        )}
      </div>
    </div>
  );
}

export function HomeAnalyticsSection({
  isApproved,
  days,
  onDaysChange,
  metrics,
  onMetricChange,
  kpi,
  trends,
  loading,
  onRefresh,
}: HomeAnalyticsSectionProps) {
  const [rangeOpen, setRangeOpen] = useState(false);
  const [customizeOpen, setCustomizeOpen] = useState(false);
  const rangeRef = useRef<HTMLDivElement>(null);
  const customizeRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!rangeOpen && !customizeOpen) return;
    const handleOutside = (e: MouseEvent) => {
      if (rangeRef.current && !rangeRef.current.contains(e.target as Node)) {
        setRangeOpen(false);
      }
      if (
        customizeRef.current &&
        !customizeRef.current.contains(e.target as Node)
      ) {
        setCustomizeOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [rangeOpen, customizeOpen]);

  const activeTimeframe =
    HOME_ANALYTICS_TIMEFRAMES.find((tf) => tf.days === days) ??
    HOME_ANALYTICS_TIMEFRAMES[0];

  return (
    <section
      aria-label="Analytics overview"
      className="mt-12 w-full max-w-[920px]"
    >
      {/* Header row matching Cloudflare Analytics */}
      <div className="flex flex-wrap items-center justify-between gap-3 pb-3">
        <div className="flex items-center gap-2.5">
          <h2 className="text-[16px] font-semibold tracking-[-0.01em] text-[#111827]">
            Analytics
          </h2>
          <Link
            href="/dashboard"
            className="text-[12px] font-medium text-[#6B7280] hover:text-[#111827] transition-colors"
          >
            View full dashboard ›
          </Link>
        </div>

        <div className="flex items-center gap-1.5">
          {/* Timeframe Dropdown */}
          <div ref={rangeRef} className="relative">
            <button
              type="button"
              onClick={() => setRangeOpen((prev) => !prev)}
              aria-expanded={rangeOpen}
              className="inline-flex h-[32px] items-center gap-1.5 rounded-[8px] border border-[#D1D5DB] bg-white px-2.5 text-[12px] font-medium text-[#111827] hover:bg-[#F9FAFB] transition-colors cursor-pointer"
            >
              <Calendar className="h-3.5 w-3.5 text-[#6B7280]" strokeWidth={1.8} />
              <span>{activeTimeframe.label}</span>
            </button>
            {rangeOpen && (
              <div className="absolute right-0 top-9 z-20 w-[164px] rounded-[10px] border border-[#E5E7EB] bg-white p-1 shadow-[0_8px_22px_rgba(0,0,0,0.08)]">
                {HOME_ANALYTICS_TIMEFRAMES.map((tf) => {
                  const active = tf.days === days;
                  return (
                    <button
                      key={tf.days}
                      type="button"
                      onClick={() => {
                        onDaysChange(tf.days);
                        setRangeOpen(false);
                      }}
                      className={`flex w-full items-center justify-between rounded-[7px] px-2.5 py-1.5 text-left text-[12px] transition-colors cursor-pointer ${
                        active
                          ? "bg-[#FFF5EC] font-semibold text-[#EE730A]"
                          : "text-[#111827] hover:bg-[#F7F8FA]"
                      }`}
                    >
                      <span>{tf.label}</span>
                      {active && <Check className="h-3.5 w-3.5 shrink-0" />}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {/* + Customize Charts */}
          <div ref={customizeRef} className="relative">
            <button
              type="button"
              onClick={() => setCustomizeOpen((prev) => !prev)}
              aria-label="Choose analytics metrics"
              title="Choose analytics metrics"
              className="flex h-[32px] w-[32px] items-center justify-center rounded-[8px] border border-transparent text-[#4B5563] hover:border-[#E5E7EB] hover:bg-[#F9FAFB] hover:text-[#111827] transition-colors cursor-pointer"
            >
              <Plus className="h-4 w-4" strokeWidth={1.9} />
            </button>
            {customizeOpen && (
              <div className="absolute right-0 top-9 z-20 w-[230px] rounded-[10px] border border-[#E5E7EB] bg-white p-2.5 shadow-[0_8px_22px_rgba(0,0,0,0.08)]">
                <p className="text-[11px] font-semibold text-[#111827]">
                  Choose cards to display
                </p>
                {([0, 1] as const).map((slot) => (
                  <div key={slot} className="mt-2">
                    <label className="block text-[10.5px] font-medium text-[#6B7280]">
                      Card {slot + 1}
                    </label>
                    <select
                      value={metrics[slot]}
                      onChange={(e) =>
                        onMetricChange(slot, e.target.value as HomeAnalyticsMetric)
                      }
                      className="mt-1 w-full rounded-[6px] border border-[#D1D5DB] bg-white px-2 py-1 text-[12px] text-[#111827] outline-none focus:border-[#EE730A]"
                    >
                      {METRIC_LIST.map((m) => (
                        <option key={m} value={m}>
                          {HOME_ANALYTICS_METRICS[m].title}
                        </option>
                      ))}
                    </select>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Refresh */}
          <button
            type="button"
            onClick={onRefresh}
            disabled={!isApproved || loading}
            aria-label="Refresh analytics"
            title="Refresh analytics"
            className="flex h-[32px] w-[32px] items-center justify-center rounded-[8px] border border-transparent text-[#4B5563] hover:border-[#E5E7EB] hover:bg-[#F9FAFB] hover:text-[#111827] disabled:opacity-40 transition-colors cursor-pointer"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`}
              strokeWidth={1.9}
            />
          </button>
        </div>
      </div>

      {/* 2 Mini Analytics Cards */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <MiniAnalyticsCard
          slot={0}
          metric={metrics[0]}
          kpi={kpi}
          points={trends[metrics[0]]}
          isApproved={isApproved}
          loading={loading}
          onSelectMetric={onMetricChange}
        />
        <MiniAnalyticsCard
          slot={1}
          metric={metrics[1]}
          kpi={kpi}
          points={trends[metrics[1]]}
          isApproved={isApproved}
          loading={loading}
          onSelectMetric={onMetricChange}
        />
      </div>
    </section>
  );
}
