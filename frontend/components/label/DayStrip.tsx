"use client";

import React from "react";
import type { ApiStudioDayFrame } from "@/lib/api";
import { dayMarkOpens, leftInDay } from "@/lib/label-studio";

const KIND: Record<string, string> = {
  scoring: "scoring frame",
  training: "training frame",
  review: "review frame",
  compare: "comparison frame",
};

/** How a frame of the day is drawn and named: this frame, saved, closed by the system, skipped, or waiting. */
function look(frame: ApiStudioDayFrame, current: boolean): { className: string; text: string } {
  if (current)
    return {
      className: "border-[var(--text-primary)] bg-[var(--cta-bg)] ring-2 ring-[var(--cta-bg)]/30",
      text: "this frame",
    };
  if (frame.status === "done") return { className: "border-[var(--success-text)] bg-[var(--success-text)]", text: "saved" };
  if (frame.status === "kept")
    return {
      className:
        "border-[var(--success-text)] bg-[repeating-linear-gradient(45deg,var(--success-text)_0_2.5px,var(--success-bg)_2.5px_5.5px)]",
      text: "nothing new, closed by itself",
    };
  if (frame.status === "skipped")
    return {
      className: "border-[var(--text-muted)] bg-[repeating-linear-gradient(-45deg,var(--text-muted)_0_2px,transparent_2px_5px)]",
      text: "skipped",
    };
  return { className: "border-[var(--text-muted)]/60 bg-transparent", text: "waiting" };
}

interface DayStripProps {
  day: ApiStudioDayFrame[];
  /** The frame on screen. */
  currentId: string;
  /** The frame a look back returns to; null outside a look back. */
  homeId: string | null;
  /** Opens a finished frame as a look back; null while no mark may open one (a save running, a saved frame held). */
  onOpen: ((auditId: string) => void) | null;
}

/** One mark per frame of the camera's day, in capture order; a saved frame, or one closed by itself, opens as a look
 * back (lib dayMarkOpens). Never shows a frame's id. */
export function DayStrip({ day, currentId, homeId, onOpen }: DayStripProps) {
  // It has the width the bar leaves: the marks shrink, they never reach under the controls at the right. The count
  // stands outside the box that cuts them; a day of many frames draws them closer, so the last one stays in reach.
  const gap = day.length > 35 ? "gap-px xl:gap-[3px]" : "gap-[2px] lg:gap-[5px]";
  return (
    <div data-day-strip className="flex min-w-0 flex-1 items-center">
      <div className={`flex min-w-0 items-center overflow-hidden p-1 ${gap}`}>
        {day.map((f, i) => {
          const { className, text } = look(f, f.audit_id === currentId);
          const title = `${f.time} · ${KIND[f.purpose] ?? "frame"} · ${text}`;
          const mark = `block h-2.5 w-[22px] min-w-[3px] shrink rounded-[3px] border-[1.5px] ${className}`;
          if (onOpen && dayMarkOpens(f, currentId, homeId)) {
            return (
              <button
                key={`${i}-${f.time}`}
                type="button"
                data-day-mark={text}
                data-day-open
                title={`${title} · click to open it`}
                aria-label={`${title} · open it`}
                onClick={() => onOpen(f.audit_id)}
                className={`${mark} cursor-pointer p-0 hover:brightness-110 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--text-primary)]`}
              />
            );
          }
          return <i key={`${i}-${f.time}`} data-day-mark={text} title={title} className={mark} />;
        })}
      </div>
      <span className="ml-1 shrink-0 text-[12px] tabular-nums text-[var(--text-muted)]">
        {leftInDay(day)} left
      </span>
    </div>
  );
}
