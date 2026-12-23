"use client";

// The fold with Datagent's 12 KPIs, each with its target and sample, and our own measures under them.

import React from "react";
import type { ApiModelSummary } from "@/lib/api-types";
import { kpiRows, ourRows, type KpiRow } from "@/lib/model-ui";
import { useNow } from "@/lib/use-now";
import { Fold } from "./Fold";

// five columns only from lg: beside the open menu a narrower box leaves the names no width
const GRID = "grid grid-cols-2 gap-x-3 lg:grid-cols-[minmax(0,1fr)_110px_90px_130px_70px]";
const TONE: Record<KpiRow["tone"], string> = {
  met: "text-[var(--success-text)]",
  missed: "text-[var(--danger-text)]",
  none: "text-[var(--text-primary)]",
};

function Rows({ rows }: { rows: KpiRow[] }) {
  return (
    <ul className="divide-y divide-[var(--border-subtle)]">
      {rows.map((r) => (
        <li key={r.key} data-kpi={r.key} className={`${GRID} py-2 text-body text-[var(--text-secondary)]`}>
          <div className="min-w-0 max-lg:col-span-2">
            <p className="font-medium text-[var(--text-primary)]">{r.label}</p>
            <p className="text-note text-[var(--text-muted)]">{r.hint}</p>
          </div>
          <div className="tabular-nums">
            <p data-kpi-value className={`font-medium ${r.verdict === "too few" ? "text-[var(--text-muted)]" : TONE[r.tone]}`}>
              {r.value}
            </p>
            {r.ci && (
              <p data-kpi-ci className="text-note text-[var(--text-muted)]">
                {r.ci}
              </p>
            )}
          </div>
          <p>{r.target && `target ${r.target}`}</p>
          <p className="tabular-nums">{r.sample}</p>
          <p className={TONE[r.tone]}>{r.verdict}</p>
        </li>
      ))}
    </ul>
  );
}

export function KpiTable({ summary }: { summary: ApiModelSummary }) {
  const ours = ourRows(summary, useNow());
  return (
    <Fold title="Datagent KPIs: all 12, with target and sample">
      <Rows rows={kpiRows(summary)} />
      {ours.length > 0 && (
        <>
          <h3 className="mt-3 border-b border-[var(--border-subtle)] pb-1.5 text-body font-medium text-[var(--text-primary)]">
            Our own measures
          </h3>
          <Rows rows={ours} />
        </>
      )}
    </Fold>
  );
}
