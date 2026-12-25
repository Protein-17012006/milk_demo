"use client";

// The line of units per photo through a day, on one scale for every day; it breaks where the shelf is not in the photo.
// A pointer or the arrow keys read each point.

import React, { useState } from "react";
import { FOCUS } from "@/components/ui/Button";
import { linePaths, lineSummary, pointText, stepPoint, UNIT_SCALE, type LinePoint } from "@/lib/model-picture";

interface UnitLineProps {
  /** hourPoints() of a day, or checkPoints() of its readings. */
  points: LinePoint[];
  /** "Units per photo, 18 Dec": read aloud, and shown with a point. */
  name: string;
  /** The top of the scale; another one only for a question's two lines, with ends. */
  top?: number;
  /** A time of `points` that gets a dashed line. */
  at?: string;
  /** The numbers and times of both ends are written under the line. */
  ends?: boolean;
  /** Classes of the line's height. */
  height?: string;
}

export function UnitLine({ points, name, top = UNIT_SCALE, at, ends = false, height = "h-10" }: UnitLineProps) {
  const [picked, setPicked] = useState<number | null>(null);
  const { line, area } = linePaths(points, top);
  const slot = 100 / points.length;
  const marked = at ? points.findIndex((p) => p.at === at) : -1;
  const known = points.filter((p) => p.value !== null);
  const here = picked === null ? null : points[picked];
  const point = (e: React.PointerEvent) => {
    const box = e.currentTarget.getBoundingClientRect();
    setPicked(Math.min(Math.max(Math.floor(((e.clientX - box.left) / box.width) * points.length), 0), points.length - 1));
  };
  return (
    <div data-model-line-chart className="min-w-0">
      <div
        role="img"
        tabIndex={0}
        aria-label={lineSummary(name, points)}
        onPointerMove={point}
        onPointerLeave={() => setPicked(null)}
        onBlur={() => setPicked(null)}
        onKeyDown={(e) => {
          if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
          e.preventDefault();
          setPicked(stepPoint(picked, e.key === "ArrowRight" ? 1 : -1, points.length));
        }}
        className={`relative w-full border-b border-[var(--border-strong)] ${height} ${FOCUS}`}
      >
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full overflow-visible" aria-hidden="true">
          {area.map((d) => (
            <path key={d} d={d} fill="var(--text-secondary)" opacity={0.08} />
          ))}
          {line.map((d) => (
            <path key={d} d={d} fill="none" stroke="var(--text-secondary)" strokeWidth={2} vectorEffect="non-scaling-stroke" />
          ))}
          {marked >= 0 && <path d={`M${(marked + 0.5) * slot} 0 V100`} stroke="var(--text-muted)" strokeDasharray="3 3" vectorEffect="non-scaling-stroke" />}
          {picked !== null && <path d={`M${(picked + 0.5) * slot} 0 V100`} stroke="var(--line)" vectorEffect="non-scaling-stroke" />}
        </svg>
        {here && (
          <span
            className="pointer-events-none absolute bottom-full z-10 mb-1 -translate-x-1/2 whitespace-nowrap rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-elevated)] px-2 py-1 text-note text-[var(--text-primary)]"
            style={{ left: `clamp(70px, ${(picked! + 0.5) * slot}%, calc(100% - 70px))` }}
          >
            {pointText(here)}
            <span className="block text-[var(--text-muted)]">{here.at}</span>
          </span>
        )}
      </div>
      <p role="status" className="sr-only">
        {here ? `${here.at}: ${pointText(here)}` : ""}
      </p>
      {ends && known.length > 0 && (
        <div aria-hidden="true" className="mt-0.5 flex justify-between text-note text-[var(--text-muted)]">
          <span>{`${known[0].value} at ${known[0].at}`}</span>
          <span>{`${known[known.length - 1].value} at ${known[known.length - 1].at}`}</span>
        </div>
      )}
    </div>
  );
}
