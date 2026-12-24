"use client";

// The day book of one figure: a dot for every day that was measured, standing over its date, and nothing where nobody
// measured. Each dot says its number where there is room; elsewhere the last, the lowest and the highest do, and any
// other when it is pointed at. Drawn in the colour of the words: orange is for marks.

import React, { useState } from "react";
import { dayLedger, dayStep, type LedgerPoint } from "@/lib/day-ledger";
import { FOCUS } from "@/components/ui/Button";

interface TrendChartProps {
  /** Rows of trendRows(). */
  rows: { label: string; value: number | null }[];
  name: string;
  /** "%": the book runs from 0 to 100. */
  unit?: string;
}

const pct = (share: number) => `${share * 100}%`;

export function TrendChart({ rows, name, unit = "" }: TrendChartProps) {
  const { points, top, lines, gaps, told } = dayLedger(rows, unit);
  const [day, setDay] = useState<number | null>(null);
  const n = points.length;
  const step = dayStep(n);
  const roomy = n <= 24; // every value has room from 700 px on
  const say = (p: LedgerPoint) => (p.value === null ? "not measured" : `${p.value.toLocaleString("en-US")}${unit}`);
  const at = day === null ? null : (points[day] ?? null);

  const move = (e: React.KeyboardEvent) => {
    const to = { ArrowLeft: (day ?? n) - 1, ArrowRight: (day ?? -1) + 1, Home: 0, End: n - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    setDay(Math.min(n - 1, Math.max(0, to)));
  };

  return (
    <div data-trend-chart className="@container select-none">
      <div
        role="slider"
        tabIndex={0}
        aria-label={`${name}, day by day`}
        aria-valuemin={1}
        aria-valuemax={n}
        aria-valuenow={(day ?? n - 1) + 1}
        aria-valuetext={at ? `${at.label}: ${say(at)}` : `${n} points, ${points[0]?.label} to ${points[n - 1]?.label}`}
        onKeyDown={move}
        onBlur={() => setDay(null)}
        onPointerMove={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          setDay(Math.min(n - 1, Math.max(0, Math.floor(((e.clientX - box.left) / box.width) * n))));
        }}
        onPointerLeave={() => setDay(null)}
        className={`relative h-[190px] pt-7 ${FOCUS} focus-visible:outline-offset-4`}
      >
        <span className="absolute left-0 top-1 text-note text-[var(--text-muted)]">{`${top.toLocaleString("en-US")}${unit}`}</span>
        <div className="relative h-full border-t border-[var(--steel)]">
          <span className="absolute inset-x-0 top-1/2 border-t border-[var(--steel)]" />
          <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full overflow-visible">
            {/* the line at the foot is whole where somebody measured and broken where nobody did */}
            <path d={points.map((p, i) => (p.value === null ? "" : `M${(i / n) * 100} 100H${((i + 1) / n) * 100}`)).join("")} stroke="var(--field)" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
            <path d={gaps.map((g) => `M${g.x0 * 100} 100H${g.x1 * 100}`).join("")} stroke="var(--field)" strokeWidth="1.5" strokeDasharray="5 6" vectorEffect="non-scaling-stroke" />
            {lines.map((run) => (
              <polyline
                key={run[0].x}
                points={run.map((p) => `${p.x * 100},${100 - (p.y ?? 0) * 100}`).join(" ")}
                fill="none"
                stroke="var(--text-secondary)"
                strokeWidth="1.5"
                vectorEffect="non-scaling-stroke"
              />
            ))}
          </svg>
          {gaps.map(
            (g) =>
              (g.x1 - g.x0) * 100 >= 18 && (
                <span key={g.from} className="absolute bottom-2 -translate-x-1/2 whitespace-nowrap text-note text-[var(--text-muted)]" style={{ left: pct((g.x0 + g.x1) / 2) }}>
                  not measured
                </span>
              )
          )}
          {at && <span className="absolute inset-y-0 border-l border-[var(--field)]" style={{ left: pct(at.x) }} />}
          {points.map(
            (p, i) =>
              p.y !== null && (
                <span key={p.label} className="absolute" style={{ left: pct(p.x), bottom: pct(p.y) }}>
                  <span className={`absolute rounded-full bg-[var(--text-primary)] ${n > 31 ? "-left-[3px] -top-[3px] h-1.5 w-1.5" : "-left-1 -top-1 h-2 w-2"}`} />
                  <span
                    className={`absolute left-0 ${p.below ? "top-1.5" : "bottom-2"} -translate-x-1/2 whitespace-nowrap text-note font-semibold text-[var(--text-primary)] ${
                      day !== null ? (i === day ? "" : "hidden") : told.includes(i) ? "" : roomy ? "hidden @[700px]:block" : "hidden"
                    }`}
                  >
                    {say(p)}
                  </span>
                </span>
              )
          )}
        </div>
      </div>
      <div aria-hidden="true" className="relative mt-2 h-5">
        {points.map((p, i) => {
          const shown = at ? i === day : (n - 1 - i) % step === 0;
          const narrow = !at && (n - 1 - i) % (step * (n <= 7 ? 1 : 4)) !== 0; // a phone has room for a few dates only
          return (
            shown && (
              <span
                key={p.label}
                className={`absolute -translate-x-1/2 whitespace-nowrap text-note ${narrow ? "hidden @[700px]:block" : ""} ${at ? "font-semibold text-[var(--text-primary)]" : p.value === null ? "text-[var(--text-muted)]" : "text-[var(--text-secondary)]"}`}
                style={{ left: pct(p.x) }}
              >
                {p.label}
                {at && p.value === null && ": not measured"}
              </span>
            )
          );
        })}
      </div>
    </div>
  );
}
