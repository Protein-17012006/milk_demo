// The period as one small picture beside its sentence: how often products were in stock on each day, from never at the foot to
// always at the top, from the first day that was measured to the last. It has no words; the chart under it has them. A day in
// between that nobody measured breaks the line.

import React from "react";
import { dayLedger } from "@/lib/day-ledger";

const pct = (share: number) => `${share * 100}%`;

interface PeriodSparkProps {
  /** Percent for each day, null where nobody measured. */
  values: (number | null)[];
  className?: string;
}

export function PeriodSpark({ values, className = "" }: PeriodSparkProps) {
  const measured = values.slice(values.findIndex((v) => v !== null), values.findLastIndex((v) => v !== null) + 1);
  const { points, lines } = dayLedger(measured.map((value) => ({ label: "", value })), "%");
  const last = points.at(-1);
  if (!last || lines.length === 0) return null;
  const path = (run: typeof points) => run.map((p) => `${p.x * 100} ${100 - (p.y ?? 0) * 100}`).join("L");
  return (
    <span aria-hidden="true" data-period-spark className={`relative block h-11 w-[220px] shrink-0 ${className}`}>
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full overflow-visible">
        {lines.map((run) => (
          <React.Fragment key={run[0].x}>
            <path d={`M${path(run)}L${run[run.length - 1].x * 100} 100L${run[0].x * 100} 100Z`} fill="var(--chart)" opacity={0.14} />
            <path d={`M${path(run)}`} fill="none" stroke="var(--chart)" strokeWidth="2" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
          </React.Fragment>
        ))}
      </svg>
      {last.y !== null && <span className="absolute h-[7px] w-[7px] -translate-x-1/2 translate-y-1/2 rounded-full bg-[var(--chart)]" style={{ left: pct(last.x), bottom: pct(last.y) }} />}
    </span>
  );
}
