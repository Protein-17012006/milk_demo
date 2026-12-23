"use client";

// The fold with the numbers by labelled day and by time of day: small tables, grey, never a verdict.

import React from "react";
import type { ApiModelSummary } from "@/lib/api-types";
import { PERIODS, PERIOD_NOTE, dayRows, periodRows, periodSkuRows } from "@/lib/model-ui";
import { Fold } from "./Fold";

function Table({ head, rows }: { head: string[]; rows: { key: string; cells: React.ReactNode[] }[] }) {
  return (
    <table className="w-full max-w-[640px] text-left text-body text-[var(--text-secondary)]">
      <thead className="border-b border-[var(--border-subtle)] text-note text-[var(--text-muted)]">
        <tr>
          {head.map((h) => (
            <th key={h} className="py-1.5 pr-3 align-bottom font-medium">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody className="divide-y divide-[var(--border-subtle)] tabular-nums">
        {rows.map((r) => (
          <tr key={r.key}>
            {r.cells.map((cell, i) => (
              <td key={i} className="py-1.5 pr-3">
                {cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function ByDay({ summary }: { summary: ApiModelSummary }) {
  const periods = summary.by_period;
  const skus = periods ? periodSkuRows(periods) : [];
  return (
    <Fold title="By day and time of day">
      <div className="space-y-4">
        <Table
          head={["Day", "Frames", "Right name", "Right count, within 2"]}
          rows={dayRows(summary).map((d) => ({ key: d.day, cells: [d.day, d.frames, d.name, d.count] }))}
        />
        {periods && (
          <div data-by-period className="space-y-3">
            <Table
              head={["Time of day", "Frames", "Right name", "On the shelf or not"]}
              rows={periodRows(periods).map((p) => ({
                key: p.key,
                cells: [`${p.label}, ${p.hours}`, p.frames, p.name, p.shelf],
              }))}
            />
            {skus.length > 0 && (
              <Table
                head={["Found right", ...PERIODS.map((p) => p.label)]}
                rows={skus.map((s) => ({ key: s.sku, cells: [summary.sku_names?.[s.sku] ?? s.sku, ...s.found] }))}
              />
            )}
            <p className="max-w-[80ch] text-note text-[var(--text-muted)]">{PERIOD_NOTE}</p>
          </div>
        )}
      </div>
    </Fold>
  );
}
