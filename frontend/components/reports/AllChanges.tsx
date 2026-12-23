"use client";

// "All changes": every change of the Dashboard's period and category, newest first, a page at a time.

import React, { useState } from "react";
import type { ApiShelfEvent, ApiShelfEventsResponse } from "@/lib/api";
import { foldEvents } from "@/lib/changes";
import { useRead } from "@/lib/use-read";
import { NONE_RATED } from "@/lib/reliability-ui";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { allUnrated, ChangeRow } from "./ChangeRow";

export type ChangeKind = "all" | "alerts" | "restocked";

const KINDS: { id: ChangeKind; label: string }[] = [
  { id: "all", label: "All" },
  { id: "alerts", label: "Alerts" },
  { id: "restocked", label: "Restocked" },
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

export function AllChanges({ load, now, accuracy, empty, onPhotos, onClose }: AllChangesProps) {
  const [kind, setKind] = useState<ChangeKind>("all");
  const first = useRead(kind, "", () => load(kind));
  const [older, setOlder] = useState<Older | null>(null);
  const [busy, setBusy] = useState(false);
  const [moreFailed, setMoreFailed] = useState(false);

  const paged = older?.kind === kind ? older : null;
  const items = first.data ? [...first.data.items, ...(paged?.items ?? [])] : null;
  const cursor = paged ? paged.cursor : (first.data?.next_cursor ?? null);
  const unrated = allUnrated(items ?? []);
  const showStore = new Set(items?.map((e) => e.store_id)).size > 1;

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
      <div className="flex gap-1.5">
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
          >
            {k.label}
          </Button>
        ))}
      </div>

      {!items ? (
        first.failed ? (
          <LoadFailed what="The changes" onRetry={first.reload} busy={first.busy} className="mt-3" />
        ) : (
          <ChangesLoading rows={4} />
        )
      ) : items.length === 0 && !cursor ? (
        <p className="py-6 text-body text-[var(--text-muted)]">{empty}</p>
      ) : (
        <>
          {unrated && <p className="pt-3 text-note text-[var(--text-muted)]">{NONE_RATED}</p>}
          <ul className="divide-y divide-[var(--border-subtle)]">
            {foldEvents(items).map((fold) => (
              <ChangeRow key={fold.head.event_key + fold.head.store_id} fold={fold} openable now={now} showStore={showStore} unrated={unrated} onPhotos={onPhotos} />
            ))}
          </ul>
          {moreFailed ? (
            <LoadFailed what="The changes" onRetry={() => void loadMore()} />
          ) : (
            cursor && (
              <Button block busy={busy} onClick={() => void loadMore()}>
                Load more
              </Button>
            )
          )}
        </>
      )}
    </Dialog>
  );
}
