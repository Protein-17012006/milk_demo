"use client";

// The changes of one product under its own bay, a line for each day: for a phone, where What changed is out of sight.

import React from "react";
import { ChevronDown } from "lucide-react";
import type { ApiShelfEvent } from "@/lib/api";
import { tallies } from "@/lib/changes";
import { changesBySlot, dayHeading } from "@/lib/day-strip";
import { FOCUS } from "@/components/ui/Button";

const DAYS = 5;

export function DaysButton({ name, open, onOpen }: { name: string; open: boolean; onOpen: (open: boolean) => void }) {
  return (
    <button
      type="button"
      data-product-changes
      aria-expanded={open}
      aria-label={`Changes of ${name}`}
      onClick={() => onOpen(!open)}
      // 40 px for a finger, without making the row higher
      className={`relative -my-3 ml-auto flex h-10 shrink-0 cursor-pointer items-center gap-1 self-start pl-3 text-note font-medium text-[var(--text-primary)] xl:hidden ${FOCUS}`}
    >
      Changes
      <ChevronDown aria-hidden="true" className={`h-4 w-4 transition-transform motion-reduce:transition-none ${open ? "rotate-180" : ""}`} />
    </button>
  );
}

/** changes: of this product, newest first. */
export function ProductDays({ changes, now, onDay }: { changes: ApiShelfEvent[]; now: Date; onDay: (day: string) => void }) {
  const days = [...changesBySlot(changes, 14)].slice(0, DAYS);
  return (
    <ul data-product-days className="relative border-t-[1.5px] border-[var(--steel)] py-1 xl:hidden">
      {days.map(([day, items]) => (
        <li key={day}>
          <button type="button" onClick={() => onDay(day)} className={`flex min-h-10 w-full cursor-pointer items-center gap-3 text-left text-note text-[var(--text-secondary)] ${FOCUS}`}>
            <span className="w-[112px] shrink-0 font-medium text-[var(--text-primary)] underline decoration-[var(--field)] decoration-[1.5px] underline-offset-4">{dayHeading(day, now)}</span>
            <span>{tallies(items)[0].words.join(", ")}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
