"use client";

// "Day by day": one row for each day and version, newest first; a press opens the day under its row (3.4).

import React, { useState } from "react";
import { ChevronDown } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import type { ApiModelPage } from "@/lib/api-types";
import { DAY_ROWS, dayList, noPhotosRow, rowKey } from "@/lib/model-days";
import { DayRow, ROW_GRID } from "./DayRow";
import { NoData } from "./NoData";

const KEY = [
  ["right", "bg-[var(--right-bar)]"],
  ["missed", "border-2 border-[var(--mark)]"],
  ["called something else", "bg-[var(--mark)]"],
];

/** What the three looks of the bar mean. */
function Colours({ className }: { className: string }) {
  return (
    <span className={`flex flex-wrap gap-x-3 text-note text-[var(--text-secondary)] ${className}`}>
      <span className="sr-only">Colours of the bar: </span>
      {KEY.map(([word, look]) => (
        <span key={word} className="inline-flex items-center gap-1.5">
          <i aria-hidden="true" className={`h-2.5 w-3.5 rounded-sm ${look}`} />
          {word}
        </span>
      ))}
    </span>
  );
}

export function DayByDay({ page }: { page: ApiModelPage }) {
  // every opened row stays open until it is pressed again, also while the list grows and shrinks
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const [all, setAll] = useState(false);
  const gap = noPhotosRow(page.display, page.now);
  // the same short names on every row: what could be taken for another product is written in full
  const among = page.products?.map((p) => p.sku) ?? Object.keys(page.sku_names);
  const toggle = (key: string) =>
    setOpen((before) => {
      const next = new Set(before);
      if (!next.delete(key)) next.add(key);
      return next;
    });
  return (
    <Card
      title="Day by day"
      // on a phone the colours take their own line: beside the button they would not fit
      note={<Colours className="md:hidden" />}
      action={
        <div className="flex items-center gap-x-4">
          <Colours className="max-md:hidden" />
          {page.days.length > DAY_ROWS && (
            <Button size={32} data-model-earlier aria-expanded={all} onClick={() => setAll(!all)}>
              Earlier days
              <ChevronDown aria-hidden="true" className={`h-4 w-4 transition-transform motion-reduce:transition-none ${all ? "rotate-180" : ""}`} strokeWidth={1.9} />
            </Button>
          )}
        </div>
      }
    >
      {page.days.length === 0 && <NoData>No day to show yet.</NoData>}
      {page.days.length > 0 && (
        <>
          <div aria-hidden="true" className={`${ROW_GRID} hidden border-b border-[var(--border-subtle)] pb-1.5 text-note text-[var(--text-muted)] md:grid`}>
            <span className="[grid-area:day]">Day</span>
            <span className="[grid-area:line]">
              Units per photo, 06:00 to 21:00
            </span>
            <span className="[grid-area:bar]">Of 100 units, right</span>
            <span className="hidden [grid-area:note] lg:block">What stood out</span>
          </div>
          <ol className="divide-y divide-[var(--border-subtle)]">
            {gap && (
              <li data-model-gap className="grid min-h-10 grid-cols-[70px_minmax(0,1fr)] items-center gap-x-2 py-1 md:grid-cols-[64px_minmax(0,1fr)] md:gap-x-4 lg:grid-cols-[72px_minmax(0,1fr)]">
                <span className="text-body text-[var(--text-muted)]">{gap.label}</span>
                <p className="rounded-lg border border-dashed border-[var(--border-strong)] px-3 py-1 text-note text-[var(--text-muted)]">{gap.text}</p>
              </li>
            )}
            {dayList(page.days, all).map((item) =>
              item.kind === "split" ? (
                <li key={item.key} data-model-split className="flex min-h-8 items-center gap-3 text-note text-[var(--text-secondary)]">
                  <span aria-hidden="true" className="h-px w-4 bg-[var(--text-muted)] md:w-14" />
                  <span>{item.text}</span>
                  <span aria-hidden="true" className="h-px flex-1 bg-[var(--text-muted)]" />
                </li>
              ) : (
                <DayRow
                  key={rowKey(item.day)}
                  day={item.day}
                  page={page}
                  among={among}
                  saidByLine={item.saidByLine}
                  open={open.has(rowKey(item.day))}
                  onToggle={() => toggle(rowKey(item.day))}
                />
              )
            )}
          </ol>
        </>
      )}
    </Card>
  );
}
