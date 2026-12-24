"use client";

// "All changes": the changes of the Dashboard's period and category, one day at a time. Two arrows, and the left and right
// key, go to the day before and after; each product that changed is one row. Older days are read when somebody goes there.

import React, { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import type { ApiShelfEvent, ApiShelfEventsResponse } from "@/lib/api";
import { mergeAlerts } from "@/lib/alert-walk";
import { gapTexts, productDays } from "@/lib/change-words";
import { isAlert } from "@/lib/changes";
import { count } from "@/lib/format";
import { dayFrom, dayHeading, dayOf, dayRange, noChangeOn, wholeDay } from "@/lib/photo-days";
import type { ShelfNowRow } from "@/lib/shelf-now";
import { useRead } from "@/lib/use-read";
import { Button, FOCUS } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { ChangeRow } from "./ChangeRow";

export type ChangeKind = "all" | "alerts" | "restocked";

const KINDS: { id: ChangeKind; label: string; one: string }[] = [
  { id: "all", label: "All", one: "change" },
  { id: "alerts", label: "Alerts", one: "alert" },
  { id: "restocked", label: "Restocked", one: "restock" },
];

/** Grey frames in place of rows on their way. */
export function ChangesLoading({ rows }: { rows: number }) {
  return (
    <div aria-hidden="true" className="space-y-4 py-3">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="space-y-1.5">
          <Skeleton className="h-[13px] w-2/3" />
          <Skeleton className="h-[12px] w-1/3" />
        </div>
      ))}
    </div>
  );
}

interface AllChangesProps {
  /** One page of the Dashboard's period and category. */
  load: (kind: ChangeKind, cursor?: string) => Promise<ApiShelfEventsResponse>;
  /** The first page of "All", when the Dashboard has read it already: the window opens with it and does not read it again. */
  first?: ApiShelfEventsResponse;
  /** The shelf's rows: each product's picture, and what the camera saw of it after it had been counted out. */
  rows?: ShelfNowRow[] | null;
  /** Only the changes of this category; "" for all. */
  category?: string;
  /** The day the window opens at, "2026-12-17"; without it, the newest with a change. */
  at?: string | null;
  /** Whether anybody measured the shelf on a day; undefined when that is not known. */
  measured?: (day: string) => boolean | undefined;
  now: Date;
  /** "Alerts confirmed right: 7 of 10", or null. */
  accuracy: string | null;
  /** What an empty list means: nothing changed, or nothing was measured. */
  empty: string;
  onPhotos: (e: ApiShelfEvent) => void;
  onClose: () => void;
}

export function AllChanges({ load, first, rows, category = "", at = null, measured, now, accuracy, empty, onPhotos, onClose }: AllChangesProps) {
  const [kind, setKind] = useState<ChangeKind>("all");
  const [picked, setPicked] = useState<string | null>(at);
  const [given] = useState(first); // as it was on opening: a newer first page would not fit the older ones read after it
  const read = useRead(given ? null : "first", "", () => load("all"));
  const top = given ?? read.data;
  const [older, setOlder] = useState<ApiShelfEventsResponse[]>([]);

  const items = useMemo(() => (top ? mergeAlerts(top.items, older.map((p) => p.items)) : null), [top, older]);
  const cursor = (older.at(-1) ?? top)?.next_cursor ?? null;
  const { first: firstDay, last: lastDay } = dayRange(items ?? [], cursor !== null, at, now);
  const day = picked ?? (items?.length ? dayOf(items[0]) : lastDay);

  // the day on show is read to its end
  const whole = items !== null && wholeDay(day, items, cursor !== null);
  const next = useRead(items && !whole ? cursor : null, "", () => load("all", cursor ?? undefined));
  if (next.data && !older.includes(next.data)) setOlder([...older, next.data]);

  const ofDay = (items ?? []).filter((e) => dayOf(e) === day);
  const shown = ofDay.filter((e) => kind === "all" || isAlert(e) === (kind === "alerts"));
  const rowOf = useMemo(() => new Map(rows?.map((r) => [r.skuId, r])), [rows]);
  const showStore = new Set(items?.map((e) => e.store_id)).size > 1;
  const one = KINDS.find((k) => k.id === kind)?.one ?? "change";
  const before = firstDay === null || day > firstDay ? dayFrom(day, -1) : null;
  const after = day < lastDay ? dayFrom(day, 1) : null;

  const arrow = (label: string, to: string | null, Shape: typeof ChevronLeft) => (
    // kept in reach at the last day: a button that is taken away would lose the focus
    <button
      type="button"
      aria-label={to ? `${label}, ${dayHeading(to, now)}` : label}
      aria-disabled={!to}
      onClick={() => to && setPicked(to)}
      className={`flex h-9 w-9 shrink-0 cursor-pointer items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--surface-pill)] text-[var(--text-primary)] hover:bg-[var(--surface-pill-hover)] aria-disabled:cursor-default aria-disabled:opacity-40 max-md:h-10 max-md:w-10 ${FOCUS}`}
    >
      <Shape aria-hidden="true" className="h-4 w-4" />
    </button>
  );

  const nothing = items?.length === 0 && cursor === null;
  return (
    <Dialog
      name="all-changes"
      size={680}
      steady
      title={category ? `Changes in ${category}` : "All changes"}
      note={accuracy && <span data-alert-accuracy>{accuracy}</span>}
      onKeyDown={(e) => {
        if (e.ctrlKey || e.altKey || e.metaKey || e.shiftKey) return;
        const to = e.key === "ArrowLeft" ? before : e.key === "ArrowRight" ? after : null;
        if (!to || nothing) return;
        e.preventDefault();
        setPicked(to);
      }}
      onClose={onClose}
    >
      {nothing ? (
        <p className="py-6 text-body text-[var(--text-muted)]">{empty}</p>
      ) : (
        <>
          <div className="sticky -top-1.5 z-10 -mx-4 flex flex-wrap items-center gap-x-6 gap-y-3 border-b border-[var(--border-subtle)] bg-[var(--surface-elevated)] px-4 pb-3 pt-1.5 sm:-mx-5 sm:px-5">
            <div className="flex items-center gap-2">
              {arrow("Day before", before, ChevronLeft)}
              {arrow("Day after", after, ChevronRight)}
              <div className="ml-1.5" aria-live="polite">
                <h3 data-change-day={day} className="text-title font-medium leading-tight">
                  {dayHeading(day, now)}
                </h3>
                {shown.length > 0 && (
                  <p data-day-count className="text-note text-[var(--text-secondary)]">
                    {count(shown.length, one)}
                    {!whole && " so far"}
                  </p>
                )}
              </div>
            </div>
            <div role="group" aria-label="Show" className="flex gap-1.5 sm:ml-auto">
              {KINDS.map((k) => (
                <Button key={k.id} size={32} kind={kind === k.id ? "neutral" : "quiet"} aria-pressed={kind === k.id} className="min-w-14" onClick={() => setKind(k.id)}>
                  {k.label}
                </Button>
              ))}
            </div>
          </div>

          {!items ? (
            read.failed ? (
              <LoadFailed what="The changes" onRetry={read.reload} busy={read.busy} className="mt-3" />
            ) : (
              <ChangesLoading rows={4} />
            )
          ) : (
            <>
              {gapTexts(shown).map((gap) => (
                <p key={gap} data-shelf-event-gap className="pt-3 text-body text-[var(--text-secondary)]">
                  {gap}
                </p>
              ))}
              {shown.length > 0 && (
                <ul key={`${day}|${kind}`}>
                  {productDays(shown).map((of) => (
                    <ChangeRow key={of.id} of={of} partly={!whole} imageUrl={rowOf.get(of.items[0].sku_id)?.imageUrl} again={rowOf.get(of.items[0].sku_id)?.seen} showStore={showStore} onPhotos={onPhotos} />
                  ))}
                </ul>
              )}
              {!whole ? (
                next.failed ? (
                  <LoadFailed what="The earlier changes" onRetry={next.reload} busy={next.busy} className="mt-3" />
                ) : (
                  <ChangesLoading rows={2} />
                )
              ) : (
                shown.length === 0 && (
                  <p data-day-quiet className="py-6 text-body text-[var(--text-secondary)]">
                    {noChangeOn(day, ofDay.length > 0 || measured?.(day), kind, now)}
                  </p>
                )
              )}
            </>
          )}
        </>
      )}
    </Dialog>
  );
}
