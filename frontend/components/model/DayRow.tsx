"use client";

// One row of "Day by day": the day, its line of units per hour, their number, the right and wrong bar and what stood
// out; the opened day under it (3.4).

import React from "react";
import { ChevronRight } from "lucide-react";
import { FOCUS } from "@/components/ui/Button";
import type { ApiModelDay, ApiModelPage } from "@/lib/api-types";
import { barCell, sizeNote, stoodOutText, unitsCell } from "@/lib/model-days";
import { hourPoints } from "@/lib/model-picture";
import { dayText } from "@/lib/time";
import { DayDetails } from "./DayDetails";
import { ShareBar } from "./ShareBar";
import { UnitLine } from "./UnitLine";

/** The columns of a row and of the heads over them; on a phone the line goes under the day and its bar. */
export const ROW_GRID =
  "grid grid-cols-[70px_minmax(0,1fr)_auto] items-center gap-x-2 gap-y-1 [grid-template-areas:'day_bar_bar'_'line_line_units'_'note_note_note'] " +
  "md:grid-cols-[64px_minmax(0,1fr)_52px_200px] md:gap-x-4 md:[grid-template-areas:'day_line_units_bar'_'._note_note_note'] " +
  "lg:grid-cols-[72px_minmax(0,1fr)_52px_252px_minmax(0,1fr)] lg:[grid-template-areas:'day_line_units_bar_note']";

const DASHED = "rounded-md border border-dashed border-[var(--border-strong)] px-2 py-0.5 text-center text-note text-[var(--text-muted)]";

interface DayRowProps {
  day: ApiModelDay;
  page: ApiModelPage;
  /** The products a short name must not be taken for. */
  among: string[];
  /** The line under the row says that its version went live. */
  saidByLine: boolean;
  open: boolean;
  onToggle: () => void;
}

export function DayRow({ day, page, among, saidByLine, open, onToggle }: DayRowProps) {
  const name = day.today ? "Today" : dayText(day.day);
  const units = unitsCell(day, page.display, page.now);
  const bar = barCell(day);
  const fall = page.questions.find((q) => q.rule === "fell_by_half");
  const hourly = Object.values(day.units_by_hour).some((v) => v !== null);
  const shown = saidByLine ? { ...day, stood_out: day.stood_out.filter((s) => s.kind !== "new_version") } : day;
  const note = [sizeNote(day), ...stoodOutText(shown, page.sku_names, among)].filter(Boolean).join(" ");
  return (
    <li data-model-day={day.day} data-version={day.version}>
      {/* the whole row can be pressed; the keyboard has the day's button, whose press arrives here too */}
      <div onClick={onToggle} className={`${ROW_GRID} min-h-10 cursor-pointer py-2 hover:bg-[var(--surface-subtle)] md:py-0.5`}>
        <button
          type="button"
          data-model-day-toggle
          aria-expanded={open}
          className={`flex min-h-10 cursor-pointer items-center gap-2 rounded-md text-left text-body font-medium whitespace-nowrap tabular-nums text-[var(--text-primary)] [grid-area:day] md:min-h-8 ${FOCUS}`}
        >
          <span className="min-w-[46px]">{name}</span>
          <ChevronRight
            aria-hidden="true"
            className={`h-3.5 w-3.5 shrink-0 text-[var(--text-muted)] transition-transform motion-reduce:transition-none ${open ? "rotate-90" : ""}`}
            strokeWidth={2}
          />
        </button>
        <div className="min-w-0 [grid-area:line]">
          {hourly ? (
            <UnitLine
              points={hourPoints(day.units_by_hour)}
              name={`Units per photo, ${day.today ? "today" : dayText(day.day)}`}
              at={day.today && fall ? `${Number(fall.at.slice(0, 2))}:00` : undefined}
              height="h-7"
            />
          ) : (
            <p className={DASHED}>no hourly numbers</p>
          )}
        </div>
        <p className="text-right text-body whitespace-nowrap tabular-nums text-[var(--text-primary)] [grid-area:units]">
          {units ? (
            <>
              {units.n}
              <span className="md:sr-only"> {units.unit}</span>
              {units.after === "now" && " now"}
              {units.after && units.after !== "now" && (
                <span className="text-note text-[var(--text-muted)] md:block md:leading-none"> {units.after}</span>
              )}
            </>
          ) : (
            hourly && <span className="text-note text-[var(--text-muted)]">not known</span>
          )}
        </p>
        <div className="flex min-w-0 items-center gap-2 text-body tabular-nums [grid-area:bar]">
          {bar.kind === "bar" && (
            <>
              <ShareBar
                right={bar.parts[0]}
                missed={bar.parts[1]}
                wrong={bar.parts[2]}
                label={`${dayText(day.day)}, of 100 units`}
                pale={bar.pale}
                height={12}
                className="min-w-0 flex-1"
              />
              <span className="shrink-0 font-medium whitespace-nowrap text-[var(--text-primary)]">
                {bar.parts[0]}
                <span className="font-normal text-[var(--text-secondary)] md:sr-only"> right</span>
              </span>
            </>
          )}
          {bar.kind === "count" && (
            <span className="whitespace-nowrap text-[var(--text-primary)]">
              {bar.text}
              <span className="text-[var(--text-secondary)]"> right</span>
            </span>
          )}
          {bar.kind === "none" && <span className={`flex-1 ${DASHED}`}>{bar.text}</span>}
        </div>
        <p className={`min-w-0 text-note text-[var(--text-secondary)] [grid-area:note] ${note ? "" : "max-lg:hidden"}`}>{note}</p>
      </div>
      {open && <DayDetails day={day} page={page} />}
    </li>
  );
}
