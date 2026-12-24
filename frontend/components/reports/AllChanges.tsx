"use client";

// "All changes": every change of the Dashboard's period and category, day by day, newest first, a page at a time.

import React, { useState } from "react";
import type { ApiShelfEvent, ApiShelfEventsResponse } from "@/lib/api";
import { mergeAlerts } from "@/lib/alert-walk";
import { changesByDay } from "@/lib/changes";
import { dayCount, dayHeading } from "@/lib/photo-days";
import type { UnitPicture } from "@/lib/unit-picture";
import { useRead } from "@/lib/use-read";
import { NONE_RATED } from "@/lib/reliability-ui";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { allUnrated, ChangeRow } from "./ChangeRow";
import { FLAT, SQUARE } from "./ShelfParts";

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
  /** The picture of a unit, by SKU; a product without one is a plain pack. */
  pictures?: Map<string, UnitPicture>;
  now: Date;
  /** "Alerts confirmed right: 7 of 10", or null. */
  accuracy: string | null;
  /** What an empty list means: nothing changed, or nothing was measured. */
  empty: string;
  onPhotos: (e: ApiShelfEvent) => void;
  onClose: () => void;
}

interface Older {
  kind: ChangeKind;
  items: ApiShelfEvent[];
  cursor: string | null;
}

export function AllChanges({ load, first, pictures, now, accuracy, empty, onPhotos, onClose }: AllChangesProps) {
  const [kind, setKind] = useState<ChangeKind>("all");
  const [given] = useState(first); // as it was on opening: a newer first page would not fit the older ones read after it
  const read = useRead(given && kind === "all" ? null : kind, "", () => load(kind));
  const top = kind === "all" && given ? given : read.data;
  const [older, setOlder] = useState<Older | null>(null);
  const [busy, setBusy] = useState(false);
  const [moreFailed, setMoreFailed] = useState(false);

  const paged = older?.kind === kind ? older : null;
  const items = top ? mergeAlerts(top.items, [paged?.items ?? []]) : null;
  const cursor = paged ? paged.cursor : (top?.next_cursor ?? null);
  const unrated = allUnrated(items ?? []);
  const showStore = new Set(items?.map((e) => e.store_id)).size > 1;
  const days = changesByDay(items ?? []);
  const one = KINDS.find((k) => k.id === kind)?.one ?? "change";

  const loadMore = async () => {
    if (!cursor) return;
    setBusy(true);
    setMoreFailed(false);
    try {
      const page = await load(kind, cursor);
      setOlder({ kind, items: [...(paged?.items ?? []), ...page.items], cursor: page.next_cursor });
    } catch {
      setMoreFailed(true);
    }
    setBusy(false);
  };

  return (
    <Dialog name="all-changes" size={680} title="All changes" note={accuracy && <span data-alert-accuracy>{accuracy}</span>} onClose={onClose}>
      <div className="flex gap-1.5 pt-1">
        {KINDS.map((k) => (
          <Button
            key={k.id}
            size={32}
            kind={kind === k.id ? "neutral" : "quiet"}
            aria-pressed={kind === k.id}
            onClick={() => {
              setKind(k.id);
              setMoreFailed(false);
            }}
            className={SQUARE}
          >
            {k.label}
          </Button>
        ))}
      </div>

      {!items ? (
        read.failed ? (
          <LoadFailed what="The changes" onRetry={read.reload} busy={read.busy} className={`mt-3 ${FLAT}`} />
        ) : (
          <ChangesLoading rows={4} />
        )
      ) : items.length === 0 && !cursor ? (
        <p className="py-6 text-body text-[var(--text-muted)]">{empty}</p>
      ) : (
        <>
          {unrated && <p className="pt-3 text-note text-[var(--text-muted)]">{NONE_RATED}</p>}
          {days.map(({ day, folds }, i) => {
            const cut = i === days.length - 1 && cursor !== null; // where the page ends, the day may go on
            const n = folds.reduce((sum, f) => sum + 1 + f.earlier.length, 0);
            return (
              <section key={day} data-change-day={day} className="pt-3">
                <h3 className="sticky top-0 z-10 -mx-4 flex flex-wrap items-baseline justify-between gap-x-4 border-b-[1.5px] border-[var(--steel)] bg-[var(--surface-elevated)] px-4 pb-1.5 pt-3 sm:-mx-5 sm:px-5">
                  <span className="text-title font-semibold">{dayHeading(day, now)}</span>
                  <span data-day-count className="text-note text-[var(--text-secondary)]">
                    {dayCount(n, one, cut)}
                  </span>
                </h3>
                <ul>
                  {folds.map((fold) => (
                    <ChangeRow
                      key={fold.head.event_key + fold.head.store_id}
                      fold={fold}
                      cut={cut}
                      picture={pictures?.get(fold.head.sku_id)}
                      showStore={showStore}
                      unrated={unrated}
                      onPhotos={onPhotos}
                    />
                  ))}
                </ul>
              </section>
            );
          })}
          <div className="pt-4">
            {moreFailed ? (
              <LoadFailed what="The changes" onRetry={() => void loadMore()} className={FLAT} />
            ) : (
              cursor && (
                <Button block busy={busy} onClick={() => void loadMore()} className={SQUARE}>
                  Load more
                </Button>
              )
            )}
          </div>
        </>
      )}
    </Dialog>
  );
}
