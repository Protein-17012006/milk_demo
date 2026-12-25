"use client";

// The small columns of a lost group, one a day: the share lost. A pointer or the keyboard reads each; a press opens it.

import React, { useState } from "react";
import { FOCUS_INSIDE } from "@/components/ui/Button";
import type { ApiLostGroup } from "@/lib/api-types";
import { dayColumns } from "@/lib/model-groups";
import { dayText } from "@/lib/time";

const KINDS = {
  none: "border border-dashed border-[var(--border-strong)]",
  pale: "bg-[var(--surface-pill)] [&>i]:opacity-45",
  full: "bg-[var(--surface-pill)]",
};

export function DayColumns({ group, title, onOpen }: { group: ApiLostGroup; title: string; onOpen: (day: string) => void }) {
  const [shown, setShown] = useState<number | null>(null);
  const columns = dayColumns(group);
  if (columns.length === 0) return <div />;
  const here = shown === null ? null : columns[shown];
  return (
    <div role="group" aria-label={`${title}, day by day`} className="relative self-end max-lg:max-w-[280px]">
      <div className="flex h-8 gap-0.5" onPointerLeave={() => setShown(null)}>
        {columns.map((c, i) => (
          <button
            key={c.day}
            type="button"
            aria-label={`${dayText(c.day)}: ${c.text}`}
            aria-disabled={c.lost ? undefined : true}
            // a day without a loss has no photo to open: a press only says its number
            onClick={() => (c.lost ? onOpen(c.day) : setShown(i))}
            onPointerEnter={() => setShown(i)}
            onFocus={() => setShown(i)}
            onBlur={() => setShown(null)}
            className={`relative min-w-0 flex-1 overflow-hidden rounded-[3px] hover:shadow-[inset_0_0_0_1px_var(--text-primary)] ${c.lost ? "cursor-pointer" : "cursor-default"} ${KINDS[c.kind]} ${FOCUS_INSIDE}`}
          >
            {c.height > 0 && <i aria-hidden="true" className="absolute inset-x-0 bottom-0 block bg-[var(--mark)]" style={{ height: `${c.height}%` }} />}
          </button>
        ))}
      </div>
      {here && (
        <span
          role="status"
          className="pointer-events-none absolute bottom-full z-20 mb-1 -translate-x-1/2 whitespace-nowrap rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-elevated)] px-2 py-1 text-note text-[var(--text-primary)]"
          style={{ left: `clamp(40px, ${((shown! + 0.5) / columns.length) * 100}%, calc(100% - 40px))` }}
        >
          <b className="block font-medium">{dayText(here.day)}</b>
          {here.text}
        </span>
      )}
      <p aria-hidden="true" className="mt-0.5 flex justify-between text-note tabular-nums text-[var(--text-muted)]">
        <span>{dayText(columns[0].day)}</span>
        <span>{dayText(columns[columns.length - 1].day)}</span>
      </p>
    </div>
  );
}
