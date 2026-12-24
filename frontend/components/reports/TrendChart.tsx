"use client";

// The day book of one figure: a dot for every day that was measured, standing over its date, and nothing where nobody
// measured. The lowest and the last say their number, any other when it is pointed at with the mouse or the keyboard.
// Pressing a day opens the list of its changes.

import React, { useState } from "react";
import { dayLedger, dayStep, type LedgerPoint } from "@/lib/day-ledger";
import type { Slot } from "@/lib/day-strip";
import { FOCUS } from "@/components/ui/Button";

interface TrendChartProps {
  slots: Slot[];
  /** The figure at each place, null where nobody measured. */
  values: (number | null)[];
  name: string;
  /** "%": the book runs from 0 to 100. */
  unit?: string;
  /** A day, or an hour of today, was pressed. */
  onOpen: (key: string) => void;
}

const pct = (share: number) => `${share * 100}%`;
/** Words centred on a place, but never past the ends of the drawing. half: half their width. */
const inside = (x: number, half: number): React.CSSProperties => ({ left: `clamp(${half}px, ${pct(x)}, calc(100% - ${half}px))` });

export function TrendChart({ slots, values, name, unit = "", onOpen }: TrendChartProps) {
  const { points, top, lines, gaps, told } = dayLedger(slots.map((s, i) => ({ label: s.name, value: values[i] ?? null })), unit);
  const [at, setAt] = useState<number | null>(null); // the place that is pointed at
  const n = points.length;
  const step = dayStep(n);
  const roomy = n <= 14; // every date has room
  const say = (p: LedgerPoint) => p.value === null ? "not measured" : `${p.value.toLocaleString("en-US")}${unit}`;
  const words = (i: number) => (slots[i].ahead ? "still to come" : say(points[i]));

  const last = points.findLastIndex((p) => p.value !== null);
  const shownAt = at ?? last;
  // hours that have not begun cannot be opened
  const end = slots.findLastIndex((s) => !s.ahead);

  const move = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      return onOpen(slots[Math.min(end, shownAt)].key);
    }
    const to = { ArrowLeft: shownAt - 1, ArrowRight: shownAt + 1, Home: 0, End: end }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    setAt(Math.min(end, Math.max(0, to)));
  };
  const placeOf = (e: React.PointerEvent | React.MouseEvent) => {
    const box = e.currentTarget.getBoundingClientRect();
    return Math.min(n - 1, Math.max(0, Math.floor(((e.clientX - box.left) / box.width) * n)));
  };

  return (
    <div data-trend-chart className="select-none">
      <div className="flex items-baseline justify-between gap-x-4">
        <p data-trend-told className="whitespace-nowrap text-body font-medium text-[var(--text-primary)]">
          {points[shownAt]?.label}: {words(shownAt)}
        </p>
        <p className="text-right text-note text-[var(--text-muted)]">Press {n === 24 ? "an hour" : "a day"} to see what changed</p>
      </div>
      <div
        role="slider"
        tabIndex={0}
        aria-label={`${name}, ${n === 24 ? "hour by hour" : "day by day"}: the arrow keys go through them, Enter opens the changes`}
        aria-valuemin={1}
        aria-valuemax={n}
        aria-valuenow={shownAt + 1}
        aria-valuetext={`${points[shownAt]?.label}: ${words(shownAt)}`}
        onKeyDown={move}
        onPointerMove={(e) => e.pointerType === "mouse" && setAt(placeOf(e))}
        onPointerLeave={() => setAt(null)}
        onBlur={() => setAt(null)}
        onClick={(e) => {
          const i = placeOf(e);
          if (!slots[i].ahead) onOpen(slots[i].key);
        }}
        className={`@container relative ml-10 mt-1 cursor-pointer ${FOCUS}`}
      >
        {at !== null && !slots[at].ahead && (
          // as wide as the day's own column, and never too thin to see
          <span
            className={`absolute top-1 min-w-4 -translate-x-1/2 rounded-md bg-[var(--surface-pill)] ${n > 31 ? "bottom-[22px]" : "-bottom-0.5"}`}
            style={{ left: pct(points[at].x), width: pct(1 / n) }}
          />
        )}
        <div className="relative h-[248px] pt-6 max-sm:h-[212px]">
          <div className="relative h-full border-t border-dashed border-[var(--border-strong)]">
            <span className="absolute inset-x-0 top-1/2 border-t border-dashed border-[var(--border-strong)]" />
            {[1, 0.5, 0].map(
              (share) =>
                // half a time out of stock is no number
                Number.isInteger(top * share) && (
                  <span key={share} className="absolute right-full -translate-y-1/2 whitespace-nowrap pr-2 text-note leading-none text-[var(--text-muted)]" style={{ top: pct(1 - share) }}>
                    {`${(top * share).toLocaleString("en-US")}${unit}`}
                  </span>
                )
            )}
            <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full overflow-visible">
              {/* the line at the foot is whole where somebody measured and broken where nobody did */}
              <path d={points.map((p, i) => (p.value === null ? "" : `M${(i / n) * 100} 100H${((i + 1) / n) * 100}`)).join("")} stroke="var(--line)" strokeWidth="1" vectorEffect="non-scaling-stroke" />
              <path d={gaps.map((g) => `M${g.x0 * 100} 100H${g.x1 * 100}`).join("")} stroke="var(--line)" strokeWidth="1" strokeDasharray="3 5" vectorEffect="non-scaling-stroke" />
              {lines.map((run) => (
                <polyline
                  key={run[0].x}
                  points={run.map((p) => `${p.x * 100},${100 - (p.y ?? 0) * 100}`).join(" ")}
                  fill="none"
                  stroke="var(--chart)"
                  strokeWidth="2"
                  vectorEffect="non-scaling-stroke"
                />
              ))}
            </svg>
            {gaps.map(
              (g) =>
                (g.x1 - g.x0) * 100 >= 18 &&
                !slots[g.from].ahead && (
                  <span key={g.from} className="absolute bottom-2 -translate-x-1/2 whitespace-nowrap text-note text-[var(--text-muted)]" style={{ left: pct((g.x0 + g.x1) / 2) }}>
                    not measured
                  </span>
                )
            )}
            {points.map((p, i) => {
              if (p.y === null) return null;
              const shown = i === at || (told.includes(i) && (at === null || Math.abs(i - at) / n > 0.12));
              return (
                <React.Fragment key={slots[i].key}>
                  <span
                    className={`absolute -translate-x-1/2 translate-y-1/2 rounded-full bg-[var(--chart)] ${n > 31 ? "h-1 w-1" : "h-[7px] w-[7px]"}`}
                    style={{ left: pct(p.x), bottom: pct(p.y) }}
                  />
                  {shown && (
                    <span
                      // its own ground: the line of the days before runs through its place
                      className={`absolute z-10 -translate-x-1/2 whitespace-nowrap rounded bg-[var(--canvas-bg)] px-1 text-note font-medium text-[var(--text-primary)] ${p.below ? "mt-1.5" : "mb-2"}`}
                      style={{ ...inside(p.x, 19), ...(p.below ? { top: pct(1 - p.y) } : { bottom: pct(p.y) }) }}
                    >
                      {say(p)}
                    </span>
                  )}
                </React.Fragment>
              );
            })}
          </div>
        </div>
        <div aria-hidden="true" className="relative mt-1.5 h-5">
          {points.map((p, i) => {
            const told = i === at;
            const shown = told || ((n - 1 - i) % step === 0 && (at === null || Math.abs(i - at) * (1 / n) > 0.09 || roomy));
            const narrow = !told && ((n - 1 - i) % (step * (n <= 7 ? 1 : n <= 14 ? 4 : 2)) !== 0 || (at !== null && Math.abs(i - at) / n < 0.14)); // a phone has room for a few dates only
            return (
              shown && (
                <span
                  key={slots[i].key}
                  className={`absolute -translate-x-1/2 whitespace-nowrap text-note ${narrow ? "hidden @[500px]:block" : ""} ${told ? "font-semibold text-[var(--text-primary)]" : p.value === null ? "text-[var(--text-muted)]" : "text-[var(--text-secondary)]"}`}
                  style={inside(p.x, 20)}
                >
                  {/* the month is said once where the days stand close */}
                  {told || !roomy || i === 0 || p.label.startsWith("1 ") ? (
                    p.label
                  ) : (
                    <>
                      <span className="@[500px]:hidden">{p.label}</span>
                      <span className="hidden @[500px]:inline">{p.label.split(" ")[0]}</span>
                    </>
                  )}
                </span>
              )
            );
          })}
        </div>
      </div>
    </div>
  );
}
