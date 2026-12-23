"use client";

// "Daily signs": five numbers worked out every hour from the real photos, no labels needed. A row opens its chart.

import React, { useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChevronRight } from "lucide-react";
import type { ApiModelHealthItem } from "@/lib/api-types";
import {
  HEALTH_METRICS,
  duplicateText,
  formatHealth,
  healthChart,
  lastHourIso,
  signRows,
  type HealthMetricInfo,
  type SignRow,
} from "@/lib/health-ui";
import { timeText } from "@/lib/time";
import type { Read } from "@/lib/use-read";
import { FOCUS_INSIDE } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";

const CAMERA_COLORS = ["var(--cta-bg)", "var(--success-text)", "var(--text-secondary)", "var(--danger-text)"];
const TICK = { fontSize: 12, fill: "var(--text-muted)" };
const GRID = "grid grid-cols-2 gap-x-3 sm:grid-cols-[minmax(0,1fr)_110px_150px]";

function Chart({ items, info }: { items: ApiModelHealthItem[]; info: HealthMetricInfo }) {
  const chart = healthChart(items, info.key);
  const domain: [number, number | "auto"] = info.key === "conf_median" ? [0, 1] : info.percent ? [0, 100] : [0, "auto"];
  return (
    <div className="space-y-2 pb-3">
      <p className="max-w-[80ch] text-body text-[var(--text-secondary)]">
        {info.what} {info.read}
      </p>
      {chart.rows.length > 0 && (
        <div className="h-[220px]">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chart.rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid stroke="var(--border-subtle)" />
              <XAxis dataKey="label" tick={TICK} stroke="var(--border-subtle)" minTickGap={28} />
              <YAxis domain={domain} tick={TICK} stroke="var(--border-subtle)" unit={info.percent ? "%" : undefined} width={48} />
              <Tooltip
                contentStyle={{
                  background: "var(--surface-elevated)",
                  border: "1px solid var(--border-subtle)",
                  borderRadius: "12px",
                  color: "var(--text-primary)",
                }}
                labelStyle={{ color: "var(--text-secondary)" }}
                formatter={(v, name) => [
                  typeof v === "number" ? formatHealth(info.key, v) : "nothing counted",
                  chart.cameras.length > 1 ? String(name) : info.label,
                ]}
              />
              {info.reference && <ReferenceLine y={info.reference.value} stroke="var(--text-muted)" strokeDasharray="4 4" />}
              {chart.cameras.length > 1 && <Legend />}
              {chart.cameras.map((camera, i) => (
                <Line
                  key={camera}
                  type="monotone"
                  dataKey={camera}
                  name={camera}
                  stroke={CAMERA_COLORS[i % CAMERA_COLORS.length]}
                  strokeWidth={2}
                  dot={{ r: 2 }}
                  isAnimationActive={false}
                  connectNulls={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

function Sign({ row, items }: { row: SignRow; items: ApiModelHealthItem[] }) {
  const [open, setOpen] = useState(false);
  const many = row.values.length > 1;
  const values = (pick: (v: SignRow["values"][number]) => React.ReactNode) =>
    row.values.length === 0 ? "—" : row.values.map((v) => <span key={v.camera} className="block">{many ? `${v.camera}: ` : ""}{pick(v)}</span>);
  return (
    <li data-sign={row.metric}>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className={`${GRID} min-h-10 w-full cursor-pointer items-center py-2 text-left text-body text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] ${FOCUS_INSIDE}`}
      >
        <span className="flex min-w-0 items-start gap-2 max-sm:col-span-2">
          <ChevronRight
            aria-hidden="true"
            className={`mt-0.5 h-4 w-4 shrink-0 text-[var(--text-muted)] transition-transform ${open ? "rotate-90" : ""}`}
            strokeWidth={1.9}
          />
          <span className="min-w-0">
            <span className="block font-medium">{row.label}</span>
            <span className="block text-note text-[var(--text-muted)]">{row.good}</span>
          </span>
        </span>
        <span className="tabular-nums max-sm:pl-6">
          <span className="text-[var(--text-muted)] sm:hidden">Last hour </span>
          {values((v) => (
            <>
              {v.last}
              {v.at && <span className="block text-note text-[var(--text-muted)]">at {v.at}</span>}
            </>
          ))}
        </span>
        <span className="tabular-nums text-[var(--text-secondary)]">
          <span className="text-[var(--text-muted)] sm:hidden">Last 14 days </span>
          {values((v) => v.range)}
        </span>
      </button>
      {open && <Chart items={items} info={HEALTH_METRICS.find((m) => m.key === row.metric)!} />}
    </li>
  );
}

export function DailySigns({ health, now }: { health: Read<{ items: ApiModelHealthItem[] }>; now: Date }) {
  const items = health.data?.items;
  const last = items ? lastHourIso(items) : null;
  const twice = items ? duplicateText(items) : null;
  return (
    <Card title="Daily signs, no labels needed" note={last ? `Last hour counted ${timeText(last, now)}` : undefined} data-live-health>
      {health.failed && !items ? (
        <LoadFailed what="The daily signs" onRetry={health.reload} busy={health.busy} />
      ) : !items ? (
        <Skeleton className="h-[240px]" />
      ) : !last ? (
        <p className="text-body text-[var(--text-secondary)]">Nothing was counted in the last 14 days.</p>
      ) : (
        <>
          <div className={`${GRID} border-b border-[var(--border-subtle)] pb-1.5 text-note font-medium text-[var(--text-muted)] max-sm:hidden`}>
            <span />
            <span>Last hour</span>
            <span>Last 14 days</span>
          </div>
          <ul className="divide-y divide-[var(--border-subtle)]">
            {signRows(items, now).map((row) => (
              <Sign key={row.metric} row={row} items={items} />
            ))}
          </ul>
          {twice && <p className="mt-2 text-body text-[var(--danger-text)]">{twice}</p>}
        </>
      )}
    </Card>
  );
}
