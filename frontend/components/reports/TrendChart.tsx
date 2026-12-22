"use client";

// The line of one figure over the period. A day or hour nobody measured breaks the line; it is never drawn as 0.

import React from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

interface TrendChartProps {
  /** Rows of trendRows(). */
  rows: { label: string; value: number | null }[];
  name: string;
  /** "%": the axis runs from 0 to 100. */
  unit?: string;
}

const TICK = { fontSize: 12, fill: "var(--text-muted)" };

export function TrendChart({ rows, name, unit }: TrendChartProps) {
  return (
    <div data-trend-chart className="h-[260px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={rows} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="var(--border-subtle)" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="label" tick={TICK} axisLine={{ stroke: "var(--border-subtle)" }} tickLine={false} minTickGap={20} />
          <YAxis tick={TICK} axisLine={false} tickLine={false} unit={unit} width={44} domain={unit === "%" ? [0, 100] : [0, "auto"]} />
          <Tooltip
            formatter={(v) => (typeof v === "number" ? `${v}${unit ?? ""}` : "—")}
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
            type="linear"
            dataKey="value"
            name={name}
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
  );
}
