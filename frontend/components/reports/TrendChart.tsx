"use client";

// The day book of one figure: a dot for every day that was measured, standing over its date, and nothing where nobody
// measured. Each dot says its number where there is room; elsewhere the last, the lowest and the highest do, and any
// other when it is pointed at. Pressing a day chooses it: it gets the system's outline and its number a tag, and What
// changed shows that day alone. Drawn in the colour of the words: orange is for marks.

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
  /** The place that is chosen; null for none. */
  picked: string | null;
  onPick: (key: string | null) => void;
  /** The places where the product that is pointed at changed. */
  marked: Set<string>;
}

const pct = (share: number) => `${share * 100}%`;
/** Words centred on a place, but never past the ends of the drawing. half: half their width. */
const inside = (x: number, half: number): React.CSSProperties => ({ left: `clamp(${half}px, ${pct(x)}, calc(100% - ${half}px))` });

export function TrendChart({ slots, values, name, unit = "", picked, onPick, marked }: TrendChartProps) {
  const { points, top, lines, gaps, told } = dayLedger(slots.map((s, i) => ({ label: s.name, value: values[i] ?? null })), unit);
  const [hovered, setHovered] = useState<number | null>(null);
  const n = points.length;
  const step = dayStep(n);
  const roomy = n <= 14; // every value has room beside the figures
  const say = (p: LedgerPoint) => p.value === null ? "not measured" : `${p.value.toLocaleString("en-US")}${unit}`;
  const words = (i: number) => (slots[i].ahead ? "still to come" : say(points[i]));

  const chosen = picked === null ? -1 : slots.findIndex((s) => s.key === picked);
  const last = points.findLastIndex((p) => p.value !== null);
  const at = hovered ?? (chosen >= 0 ? chosen : null);
  const told1 = at ?? last;
  // the frame of a chosen day has room for the day alone; among 90 days it ends above the dates
  const short = (i: number) => i === chosen && i !== hovered && n <= 31;
  // hours that have not begun cannot be chosen
  const end = slots.findLastIndex((s) => !s.ahead);

  const move = (e: React.KeyboardEvent) => {
    if (e.key === "Escape" && chosen >= 0) {
      e.stopPropagation();
      return onPick(null);
    }
    const to = { ArrowLeft: chosen < 0 ? last : chosen - 1, ArrowRight: chosen < 0 ? last : chosen + 1, Home: 0, End: end }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    setHovered(null);
    onPick(slots[Math.min(end, Math.max(0, to))].key);
  };
  const placeOf = (e: React.PointerEvent | React.MouseEvent) => {
    const box = e.currentTarget.getBoundingClientRect();
    return Math.min(n - 1, Math.max(0, Math.floor(((e.clientX - box.left) / box.width) * n)));
  };

  return (
    <div data-trend-chart className="select-none">
      <div className="flex items-baseline justify-between gap-x-4">
        <p data-trend-told className="whitespace-nowrap text-body font-semibold text-[var(--text-primary)]">
          {points[told1]?.label}: {words(told1)}
        </p>
        <p className="text-right text-note text-[var(--text-muted)]">{chosen >= 0 ? "" : `Press ${n === 24 ? "an hour" : "a day"} to see what changed`}</p>
      </div>
      <div
        role="slider"
        tabIndex={0}
        aria-label={`${name}, ${n === 24 ? "hour by hour" : "day by day"}: the arrow keys choose one`}
        aria-valuemin={1}
        aria-valuemax={n}
        aria-valuenow={(chosen >= 0 ? chosen : last) + 1}
        aria-valuetext={chosen >= 0 ? `${points[chosen].label}: ${words(chosen)}` : `None chosen. ${points[last].label}: ${words(last)}`}
        onKeyDown={move}
        onPointerMove={(e) => e.pointerType === "mouse" && setHovered(placeOf(e))}
        onPointerLeave={() => setHovered(null)}
        onClick={(e) => {
          const i = placeOf(e);
          if (!slots[i].ahead) onPick(i === chosen ? null : slots[i].key);
        }}
        className={`@container relative mt-1 cursor-pointer ${FOCUS}`}
      >
        {chosen >= 0 && (
          // as wide as the day's own column, and never too thin to see
          <span
            data-picked={slots[chosen].key}
            className={`absolute top-1 min-w-4 -translate-x-1/2 border-2 border-[var(--mark)] ${n > 31 ? "bottom-[22px]" : "-bottom-0.5"}`}
            style={{ left: pct(points[chosen].x), width: pct(1 / n) }}
          />
        )}
        <div className="relative h-[178px] pt-6 xl:h-[138px]">
          <span className={`absolute left-0 top-1.5 text-note leading-none text-[var(--text-muted)] ${at !== null && points[at].x < 0.08 ? "invisible" : ""}`}>{`${top.toLocaleString("en-US")}${unit}`}</span>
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
                (g.x1 - g.x0) * 100 >= 18 &&
                !slots[g.from].ahead && (
                  <span key={g.from} className="absolute bottom-2 -translate-x-1/2 whitespace-nowrap text-note text-[var(--text-muted)]" style={{ left: pct((g.x0 + g.x1) / 2) }}>
                    not measured
                  </span>
                )
            )}
            {hovered !== null && hovered !== chosen && <span className="absolute inset-y-0 border-l border-[var(--field)]" style={{ left: pct(points[hovered].x) }} />}
            {slots.map(
              (s, i) =>
                marked.has(s.key) && (
                  <span key={s.key} data-marked={s.key} className="absolute -bottom-[3px] h-[5px] -translate-x-1/2 bg-[var(--mark)]" style={{ left: pct(points[i].x), width: `max(4px, ${pct(0.6 / n)})` }} />
                )
            )}
            {points.map((p, i) => {
              if (p.y === null) return null;
              const tag = i === chosen;
              const shown = i === at || tag || (at === null && told.includes(i));
              return (
                <React.Fragment key={slots[i].key}>
                  <span
                    className={`absolute -translate-x-1/2 translate-y-1/2 rounded-full bg-[var(--text-primary)] ${n > 31 ? "h-1.5 w-1.5" : "h-2 w-2"}`}
                    style={{ left: pct(p.x), bottom: pct(p.y) }}
                  />
                  <span
                    data-picked-value={tag ? "" : undefined}
                    className={`absolute -translate-x-1/2 whitespace-nowrap text-note font-semibold ${
                      tag ? "z-10 mb-[9px] rounded-[3px] px-1.5 py-0.5 leading-none text-white" : `text-[var(--text-primary)] ${p.below ? "mt-1.5" : "mb-2"}`
                    } ${shown ? "" : at === null && roomy ? "hidden @[560px]:block" : "hidden"}`}
                    style={{
                      ...inside(p.x, tag ? 22 : 19),
                      ...(p.below && !tag ? { top: pct(1 - p.y) } : { bottom: pct(p.y) }),
                      ...(tag ? { background: "var(--cta-bg)" } : {}),
                    }}
                  >
                    {say(p)}
                  </span>
                </React.Fragment>
              );
            })}
          </div>
        </div>
        <div aria-hidden="true" className="relative mt-1.5 h-5">
          {points.map((p, i) => {
            const told = i === at || i === chosen;
            const shown = told || ((n - 1 - i) % step === 0 && (at === null || Math.abs(i - at) * (1 / n) > 0.09 || roomy));
            const narrow = !told && ((n - 1 - i) % (step * (n <= 7 ? 1 : n <= 14 ? 4 : 2)) !== 0 || (at !== null && Math.abs(i - at) / n < 0.14)); // a phone has room for a few dates only
            return (
              shown && (
                <span
                  key={slots[i].key}
                  className={`absolute -translate-x-1/2 whitespace-nowrap text-note ${narrow ? "hidden @[560px]:block" : ""} ${told ? "font-semibold text-[var(--text-primary)]" : p.value === null ? "text-[var(--text-muted)]" : "text-[var(--text-secondary)]"}`}
                  style={inside(p.x, short(i) ? 8 : 20)}
                >
                  {/* the month is said once where the days stand close */}
                  {short(i) ? (
                    p.label.split(/[ :]/)[0]
                  ) : told || !roomy || i === 0 || p.label.startsWith("1 ") ? (
                    p.label
                  ) : (
                    <>
                      <span className="@[560px]:hidden">{p.label}</span>
                      <span className="hidden @[560px]:inline">{p.label.split(" ")[0]}</span>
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
