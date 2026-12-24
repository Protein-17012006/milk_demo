"use client";

// The two days of the Dashboard's shelf: their headings over the columns, the same two as buttons under the shelf where
// there is no room for columns, and one product's cell. A heading opens every change of its day.

import React from "react";
import { changeSlot } from "@/lib/day-strip";
import { CHANGES_ID } from "@/lib/links";
import { DEFAULT_DAYS } from "@/lib/over-time";
import type { ApiShelfEvent } from "@/lib/api";
import { dayCell, type ShelfDay } from "@/lib/shelf-days";
import type { ShelfNowRow } from "@/lib/shelf-now";
import { useFadeOnChange } from "@/components/common/news";
import { DAY_COLUMNS } from "@/components/common/ShelfList";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";

interface DaysProps {
  days: ShelfDay[];
  onOpen: (day: string) => void;
}

/** What the heading adds where a day's cells are empty or cut. */
const aside = (day: ShelfDay): string | null => (day.measured === false ? "not measured" : day.partly ? "not all changes read yet" : null);

/** Over the rows, in their columns. */
export function DayHeadings({ days, onOpen }: DaysProps) {
  return (
    <div className={`hidden items-start gap-x-3 border-b border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-5 py-1.5 @[860px]:grid ${DAY_COLUMNS}`}>
      {days.map((day, i) => (
        <div key={day.key} id={i === 0 ? CHANGES_ID : undefined} data-day-column={day.key} className={i === 0 ? "col-start-4 pl-4" : ""}>
          <Button kind="words" size={32} title={`Every change of ${day.heading}`} onClick={() => onOpen(day.key)} className="whitespace-nowrap">
            {day.heading}
          </Button>
          {aside(day) && <p className="text-note text-[var(--text-muted)]">{aside(day)}</p>}
        </div>
      ))}
    </div>
  );
}

/** Under the rows, where there is no room for columns. */
export function DayButtons({ days, onOpen }: DaysProps) {
  return (
    <div className="border-t border-[var(--border-subtle)] px-5 py-3 @[860px]:hidden">
      <h3 className="text-body text-[var(--text-secondary)]">What changed</h3>
      <div className="mt-2 grid grid-cols-2 gap-2.5">
        {days.map((day) => (
          <div key={day.key} data-day-button={day.key} className="min-w-0">
            <Button block size={32} onClick={() => onOpen(day.key)}>
              {day.heading}
            </Button>
            {aside(day) && <p className="mt-1 text-note text-[var(--text-muted)]">{aside(day)}</p>}
          </div>
        ))}
      </div>
    </div>
  );
}

interface DayCellsProps {
  row: ShelfNowRow;
  days: ShelfDay[];
  /** The changes read so far, newest first; undefined until they are, null when they could not be. */
  changes: ApiShelfEvent[] | null | undefined;
}

export function DayCells({ row, days, changes }: DayCellsProps) {
  return days.map((day, i) => (
    <div key={day.key} data-day-cell={day.key} className={`hidden min-w-0 text-body @[860px]:block ${i === 0 ? "pl-4" : ""}`}>
      {changes === undefined ? (
        <Skeleton className="h-3.5 w-24" />
      ) : (
        changes && <Cell cell={dayCell(changes.filter((e) => e.sku_id === row.skuId && dayOf(e) === day.key), day, row.notInView?.since, row.seen)} />
      )}
    </div>
  ));
}

const dayOf = (e: ApiShelfEvent) => changeSlot(e.at, DEFAULT_DAYS);

function Cell({ cell }: { cell: ReturnType<typeof dayCell> }) {
  const words = useFadeOnChange<HTMLParagraphElement>(cell?.words ?? "");
  return (
    <p ref={words} className={cell?.quiet ? "text-[var(--text-muted)]" : "text-[var(--text-secondary)]"}>
      {cell?.words}
    </p>
  );
}
