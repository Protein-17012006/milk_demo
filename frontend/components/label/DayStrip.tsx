"use client";

import React from "react";
import type { ApiStudioDayFrame } from "@/lib/api";

const KIND: Record<string, string> = {
  scoring: "scoring frame",
  training: "training frame",
  review: "review frame",
  compare: "comparison frame",
};

/** How a frame of the day is drawn and named: this frame, saved, closed by the system, skipped, or waiting. */
function look(frame: ApiStudioDayFrame, current: boolean): { className: string; text: string } {
  if (current) return { className: "border-white bg-[#EE730A] shadow-[0_0_0_2px_rgba(255,255,255,0.35)]", text: "this frame" };
  if (frame.status === "done") return { className: "border-[#22C55E] bg-[#22C55E]", text: "saved" };
  if (frame.status === "kept")
    return {
      className: "border-[#22C55E] bg-[repeating-linear-gradient(45deg,#22C55E_0_3px,#15803D_3px_6px)]",
      text: "nothing new, closed by itself",
    };
  if (frame.status === "skipped")
    return {
      className: "border-[#6B7280] bg-[repeating-linear-gradient(-45deg,#6B7280_0_2px,transparent_2px_5px)]",
      text: "skipped",
    };
  return { className: "border-[#4B5563]", text: "waiting" };
}

/** One mark per frame of the camera's day, in capture order; never shows a frame's id. */
export function DayStrip({ day, currentId }: { day: ApiStudioDayFrame[]; currentId: string }) {
  const done = day.filter((f) => f.status === "done" || f.status === "kept").length;
  return (
    <div data-day-strip className="ml-1.5 flex min-w-0 items-center gap-[5px]">
      {day.map((f, i) => {
        const { className, text } = look(f, f.audit_id === currentId);
        return (
          <i
            key={`${i}-${f.time}`}
            data-day-mark={text}
            title={`${f.time} · ${KIND[f.purpose] ?? "frame"} · ${text}`}
            className={`block h-2.5 w-[22px] shrink-0 rounded-[3px] border-[1.5px] ${className}`}
          />
        );
      })}
      <span className="ml-2 shrink-0 text-[12px] text-[#9CA3AF]">
        {done} of {day.length} {day.length === 1 ? "frame" : "frames"} done
      </span>
    </div>
  );
}
