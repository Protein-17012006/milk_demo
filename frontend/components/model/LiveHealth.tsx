"use client";

import React, { useMemo } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ApiDisplayCheck, ApiModelHealthItem } from "@/lib/api";
import {
  DISPLAY_CHECK_INFO,
  HEALTH_METRICS,
  formatHealth,
  healthChart,
  hourLabel,
  latestHealth,
  type HealthMetric,
} from "@/lib/health-ui";
import { displayCheckText } from "@/lib/model-ui";
import { Skeleton, SkeletonChart } from "@/components/ui/Skeleton";

const CAMERA_COLORS = ["var(--cta-bg)", "#3B82F6", "#10B981", "#8B5CF6"];

interface LiveHealthProps {
  health: ApiModelHealthItem[] | null;
  metric: HealthMetric;
  onMetricChange: (metric: HealthMetric) => void;
  /** From the summary of labelled frames; older backends leave it out. */
  displayCheck?: ApiDisplayCheck;
}

/** Hourly signs of how the counting model is doing, each with what it measures and how to read it, and how often the
 * worker's display check agreed with the labellers. */
export function LiveHealth({ health, metric, onMetricChange, displayCheck }: LiveHealthProps) {
  const info = HEALTH_METRICS.find((m) => m.key === metric) ?? HEALTH_METRICS[0];
  const chart = useMemo(() => healthChart(health ?? [], info.key), [health, info.key]);
  const latest = useMemo(() => latestHealth(health ?? [], info.key), [health, info.key]);
  const yDomain: [number, number | "auto"] =
    info.key === "conf_median" ? [0, 1] : info.percent ? [0, 100] : [0, "auto"];

  return (
    <section data-live-health className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--canvas-bg)] p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-[620px]">
          <h2 className="text-[15px] font-medium tracking-[-0.01em] text-[var(--text-primary)]">
            Live health, last 7 days
          </h2>
          <p className="mt-1 text-[12.5px] leading-[1.5] text-[var(--text-secondary)]">
            Worked out every hour from the real captures, with no labelling. These numbers warn early that something
            changed; whether the counts are right is what the KPIs above measure.
          </p>
        </div>
        <div role="tablist" aria-label="Health measure" className="flex flex-wrap gap-1">
          {HEALTH_METRICS.map((m) => (
            <button
              key={m.key}
              type="button"
              role="tab"
              aria-selected={m.key === info.key}
              onClick={() => onMetricChange(m.key)}
              className={`rounded-full px-3 py-1 text-[12px] font-medium transition-colors cursor-pointer ${
                m.key === info.key
                  ? "border border-[var(--border-strong)] bg-[var(--surface-pill)] text-[var(--text-primary)]"
                  : "border border-transparent text-[var(--text-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text-primary)]"
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>
      </div>

      <div
        data-health-explainer
        className="mt-4 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-4 py-3"
      >
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <p className="text-[13px] font-medium text-[var(--text-primary)]">{info.label}</p>
          {latest.length > 0 && (
            <p data-health-latest className="text-[12.5px] tabular-nums text-[var(--text-secondary)]">
              Latest:{" "}
              {latest
                .map((l) => `${formatHealth(info.key, l.value)} at ${l.label}${latest.length > 1 ? ` (${l.camera})` : ""}`)
                .join(", ")}
            </p>
          )}
        </div>
        <p className="mt-1.5 max-w-[78ch] text-[12.5px] leading-[1.55] text-[var(--text-secondary)]">
          <span className="font-medium text-[var(--text-primary)]">What it measures. </span>
          {info.what}
        </p>
        <p className="mt-1 max-w-[78ch] text-[12.5px] leading-[1.55] text-[var(--text-secondary)]">
          <span className="font-medium text-[var(--text-primary)]">How to read it. </span>
          {info.read}
        </p>
      </div>

      {health === null ? (
        <div className="mt-3" aria-label="Loading live health">
          <SkeletonChart heightClass="h-[240px]" variant="area" />
          <Skeleton className="mt-3 h-[14px] w-[72%]" />
        </div>
      ) : chart.rows.length === 0 ? (
        <p className="mt-4 text-[13px] text-[var(--text-muted)]">
          No captures in the last 7 days, so there is nothing to draw. The chart fills in as soon as the counter saves
          captures.
        </p>
      ) : (
        <>
          <div className="mt-4 h-[240px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chart.rows} margin={{ top: 12, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="var(--border-subtle)" />
                <XAxis
                  dataKey="label"
                  tick={{ fontSize: 11, fill: "var(--text-muted)" }}
                  stroke="var(--border-subtle)"
                  minTickGap={28}
                />
                <YAxis
                  domain={yDomain}
                  tick={{ fontSize: 11, fill: "var(--text-muted)" }}
                  stroke="var(--border-subtle)"
                  unit={info.percent ? "%" : undefined}
                  width={48}
                />
                <Tooltip
                  contentStyle={{
                    background: "var(--surface-elevated)",
                    border: "1px solid var(--border-subtle)",
                    borderRadius: "12px",
                    color: "var(--text-primary)",
                    fontSize: "12px",
                  }}
                  labelStyle={{ color: "var(--text-secondary)" }}
                  formatter={(v, name) => [
                    typeof v === "number" ? formatHealth(info.key, v) : "no captures",
                    chart.cameras.length > 1 ? String(name) : info.label,
                  ]}
                />
                {info.reference && (
                  <ReferenceLine
                    y={info.reference.value}
                    stroke="var(--text-muted)"
                    strokeDasharray="4 4"
                    label={{ value: info.reference.label, position: "insideTopRight", fontSize: 11, fill: "var(--text-muted)" }}
                  />
                )}
                {chart.cameras.length > 1 && <Legend wrapperStyle={{ fontSize: 12, color: "var(--text-secondary)" }} />}
                {chart.cameras.map((camera, i) => (
                  <Line
                    key={camera}
                    type="monotone"
                    dataKey={camera}
                    name={camera}
                    stroke={CAMERA_COLORS[i % CAMERA_COLORS.length]}
                    strokeWidth={2}
                    dot={{ r: 2 }}
                    activeDot={{ r: 4 }}
                    isAnimationActive={false}
                    connectNulls={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
          <HealthTotals health={health} />
        </>
      )}

      {displayCheck && (
        <div data-display-check className="mt-4 border-t border-[var(--border-subtle)] pt-3">
          <p className="text-[12.5px] font-medium text-[var(--text-primary)]">{displayCheckText(displayCheck)}</p>
          <p className="mt-1 max-w-[110ch] text-[12px] leading-[1.5] text-[var(--text-secondary)]">
            {DISPLAY_CHECK_INFO.what} {DISPLAY_CHECK_INFO.read}
          </p>
        </div>
      )}
    </section>
  );
}

/** One plain sentence on how much data the chart rests on, duplicate boxes and the model versions seen. */
function HealthTotals({ health }: { health: ApiModelHealthItem[] }) {
  const captures = health.reduce((s, h) => s + h.captures, 0);
  const hours = [...new Set(health.map((h) => h.hour))].sort();
  const lastHour = hours[hours.length - 1];
  const duplicates = health.filter((h) => h.hour === lastHour).reduce((s, h) => s + (h.duplicate_pairs ?? 0), 0);
  const versions = [...new Set(health.flatMap((h) => h.model_versions ?? []))].map((v) =>
    v === "unknown" ? "not recorded (older captures)" : v
  );
  return (
    <p data-health-totals className="mt-3 max-w-[110ch] text-[12px] leading-[1.5] text-[var(--text-muted)]">
      {captures.toLocaleString("en-US")} captures over {hours.length} {hours.length === 1 ? "hour" : "hours"} with
      data. In the latest hour ({hourLabel(lastHour)}), {duplicates} {duplicates === 1 ? "pair" : "pairs"} of boxes sat
      on the same item (should be 0). Model {versions.length === 1 ? "version" : "versions"}: {versions.join(", ")}.
    </p>
  );
}
