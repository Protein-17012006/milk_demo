"use client";

// The changes of the shelf as the Dashboard holds them: one read of the newest 200 for the whole page, and the older ones
// a page at a time when somebody asks for them or opens a day that lies further back.

import { useMemo, useState } from "react";
import type { ApiShelfEvent, ApiShelfEventsResponse, createApiClient } from "./api";
import { joinPages, readBackTo, type ChangePages } from "./day-strip";
import { DEFAULT_DAYS } from "./over-time";
import { useRead } from "./use-read";

/** The most one read of the API brings. */
export const LIMIT = 200;
const OPENING = `${DEFAULT_DAYS}|`;

export interface Changes {
  /** The changes of the chosen period and category read so far, newest first; undefined until the first answer. */
  items: ApiShelfEvent[] | undefined;
  /** The first page of them as the API sent it: "All changes" opens with it instead of reading it again. */
  first: ApiShelfEventsResponse | undefined;
  failed: boolean;
  busy: boolean;
  reload: () => void;
  /** The place of the day book the changes were read back to, while there are older ones: it may lack some. */
  readBack: string | null;
  older: { busy: boolean; failed: boolean; load: () => void };
  /** The changes of every product whatever is chosen: the shelf says when something ran out from these. */
  every: ApiShelfEvent[];
}

interface Asked {
  approved: boolean;
  days: number;
  /** "" for every category. */
  category: string;
  /** Moves when the shelf has a newer reading. */
  stamp: string;
  /** A day somebody opened: the changes are read back to it. */
  upTo: string | null;
}

export function useChanges(api: ReturnType<typeof createApiClient>, { approved, days, category, stamp, upTo }: Asked): Changes {
  const choice = `${days}|${category}`;
  const query = { days, category: category || undefined, limit: LIMIT };
  // the page opens with this one, and the shelf keeps it when another period or category is chosen
  const opening = useRead(approved ? OPENING : null, stamp, () => api.getShelfEvents({ days: DEFAULT_DAYS, limit: LIMIT }));
  const other = useRead(approved && choice !== OPENING ? choice : null, stamp, () => api.getShelfEvents(query));
  const first = choice === OPENING ? opening : other;

  const [kept, setKept] = useState<Record<string, ChangePages<ApiShelfEvent>>>({});
  const [taken, setTaken] = useState<ApiShelfEventsResponse | null>(null);
  const [wanted, setWanted] = useState<string | null>(null);

  const all = useMemo(
    () => (first.data ? joinPages({ items: first.data.items, cursor: first.data.next_cursor }, kept[choice]) : null),
    [first.data, kept, choice]
  );
  const cursor = all?.cursor ?? null;
  const readBack = readBackTo(all?.items ?? [], cursor !== null, days);

  const asked = cursor !== null && (wanted === cursor || (upTo !== null && readBack !== null && upTo <= readBack));
  const next = useRead(asked ? `${choice}|${cursor}` : null, "", () => api.getShelfEvents({ ...query, cursor: cursor ?? undefined }));
  if (all && next.data && next.data !== taken) {
    setTaken(next.data);
    setKept({ ...kept, [choice]: { items: [...all.items, ...next.data.items], cursor: next.data.next_cursor } });
  }

  return {
    items: all?.items,
    first: first.data,
    failed: first.failed,
    busy: first.busy,
    reload: first.reload,
    readBack,
    older: { busy: asked && (!next.failed || next.busy), failed: next.failed, load: next.failed ? next.reload : () => setWanted(cursor) },
    every: opening.data?.items ?? NONE,
  };
}

const NONE: ApiShelfEvent[] = [];
