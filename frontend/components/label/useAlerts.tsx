"use client";

// The alerts the team is asked about on Label: how far the answers are, the photos of the next one for the card, and the
// walk through them in the window where they are answered one after the other (AlertWindow). The rules are
// lib/alert-goal.ts. /label/?alerts=1, the address Home leads to, opens the first alert.

import React, { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { alertDays, alertGoal, alertsQuery, askOrder, type AlertGoal } from "@/lib/alert-goal";
import { changeId, joinQueue, latestVerdict, mergeAlerts, withAnswers } from "@/lib/alert-walk";
import { ApiError, type ApiEventPhotos, type ApiShelfEvent, type ApiShelfEventsResponse, type ShelfVerdict, type createApiClient } from "@/lib/api";
import { isAlert } from "@/lib/changes";
import { returnHome } from "@/lib/home-work";
import { photoAhead } from "@/lib/photo-ahead";
import { readingOf } from "@/lib/reading-line";
import { useRead, type Read } from "@/lib/use-read";
import { useAnswers, useShelf } from "@/lib/use-shelf";
import { atPlace } from "@/lib/window-places";
import { AlertWindow, type Walk } from "./AlertWindow";

const START: Walk = { queue: [], index: 0, free: false, back: false, saved: false, fromHome: false };

export interface Alerts {
  /** null until the alerts were read. */
  goal: AlertGoal | null;
  /** They could not be read, and nothing is held. */
  failed: boolean;
  busy: boolean;
  retry: () => void;
  /** The alert the window asks about first, while answers are missing. */
  first: ApiShelfEvent | null;
  /** Its photos. */
  photos: Read<ApiEventPhotos>;
  /** There is something left to ask about after the ten. */
  more: boolean;
  /** The window is open. */
  open: boolean;
  check: () => void;
  window: React.ReactNode;
}

interface Asked {
  api: ReturnType<typeof createApiClient>;
  /** Signed in as the team, and the page has read its own list: the alerts come after it. */
  wanted: boolean;
  /** The card shows the next alert's photos. */
  pictured: boolean;
  now: Date;
}

export function useAlerts({ api, wanted, pictured, now }: Asked): Alerts {
  const shelf = useShelf(wanted);
  // The alerts are those of the 14 days up to the camera's last reading, which the product list knows.
  const readAt = shelf.data ? readingOf(shelf.data.displays, now, { asOf: shelf.data.as_of }).at : null;
  const days = shelf.data ? alertDays(readAt, now) : null;
  const read = useRead(wanted && days !== null ? "alerts" : null, `${readAt}|${days}`, () => api.getShelfEvents(alertsQuery(days ?? 0)));
  const { given, keep } = useAnswers();
  const [walk, setWalk] = useState<Walk | null>(null);

  // Once none of the alerts read so far waits, the window reads the next page: older ones may still wait.
  const [older, setOlder] = useState<ApiShelfEventsResponse[]>([]);
  const latest = mergeAlerts(read.data?.items ?? [], older.map((p) => p.items));
  const items = withAnswers(latest, given);
  const cursor = older.length ? older[older.length - 1].next_cursor : (read.data?.next_cursor ?? null);
  // every alert is put in order, the answered ones too, and those are left out afterwards (lib askOrder)
  const waiting = askOrder(items.filter(isAlert)).filter((a) => !a.verdict);
  const goal = read.data ? alertGoal(items, cursor !== null) : null;
  const next = useRead(walk && waiting.length === 0 ? cursor : null, "", () =>
    api.getShelfEvents({ ...alertsQuery(days ?? 0), cursor: cursor ?? undefined })
  );
  if (next.data && !older.includes(next.data)) setOlder([...older, next.data]);

  const joined = walk ? joinQueue(walk.queue, waiting) : null;
  if (walk && joined) setWalk({ ...walk, queue: joined });

  const failed = (shelf.failed && !shelf.data) || (read.failed && !read.data);
  const busy = shelf.busy || read.busy || next.busy;
  const retry = () => {
    if (shelf.failed) void shelf.reload();
    if (read.failed) read.reload();
    if (next.failed) next.reload();
  };

  // The card's alert stands still while the window is open over it.
  const [first, setFirst] = useState<ApiShelfEvent | null>(null);
  const asked = goal?.state === "ask" ? (waiting[0] ?? null) : null;
  if (!walk && (first ? changeId(first) : "") !== (asked ? changeId(asked) : "")) setFirst(asked);

  // its photos are read once: the card shows them, and the window that opens takes them over
  const [ahead] = useState(() => photoAhead<ApiEventPhotos>());
  const photos = useRead(pictured && first ? changeId(first) : null, "", () =>
    ahead.ahead(changeId(first as ApiShelfEvent), () => api.getShelfEventPhotos((first as ApiShelfEvent).store_id, (first as ApiShelfEvent).event_key))
  );
  const loadPhotos = (storeId: string, eventKey: string) =>
    ahead.take(changeId({ store_id: storeId, event_key: eventKey }), () => api.getShelfEventPhotos(storeId, eventKey));

  const current = walk ? (walk.queue[walk.index] ?? null) : null;
  // not when the window was closed, or another alert came on, while an answer was on its way
  const goOn = (from: ApiShelfEvent, saved: boolean) =>
    setWalk((w) => (w && w.queue[w.index] === from ? { ...w, index: w.index + 1, back: false, saved } : w));

  // A new shelf plan works the last days out again, and an alert can be gone from them: the walk goes on without it.
  const gone = (error: unknown, event: ApiShelfEvent): boolean => {
    if (!(error instanceof ApiError) || error.code !== "EVENT_NOT_FOUND") return false;
    read.reload();
    goOn(event, false);
    return true;
  };

  const answer = async (verdict: ShelfVerdict) => {
    if (!current) return;
    setWalk((w) => w && { ...w, saved: false }); // so that the next "Saved." is read aloud too
    try {
      await api.saveShelfEventVerdict(current.store_id, current.event_key, verdict);
    } catch (error) {
      if (gone(error, current)) return false; // nothing was saved, and the window must not say so
      throw error;
    }
    keep(current, verdict);
    read.reload();
    goOn(current, true);
  };

  const check = () => setWalk({ ...START, free: goal?.state === "done" });
  const openFromHome = useCallback(() => setWalk({ ...START, fromHome: true }), []);
  // the page and the window's own place lie over Home; Back has left the place already
  const close = () => void ((walk?.fromHome && returnHome("alerts", atPlace() ? 2 : 1)) || setWalk(null));
  const more = waiting.length > 0 || cursor !== null;

  const back = () => setWalk((w) => w && { ...w, index: Math.max(0, w.index - 1), back: true, saved: false });

  return {
    goal,
    failed,
    busy,
    retry,
    first,
    photos,
    more,
    open: walk !== null,
    check,
    window: (
      <>
        <Suspense>
          <OpenedByAddress open={openFromHome} />
        </Suspense>
        {walk && (
          <AlertWindow
            walk={walk}
            goal={goal}
            verdict={current ? latestVerdict(current, given, latest) : undefined}
            total={items.filter(isAlert).length}
            older={cursor !== null}
            more={more}
            broken={goal ? next.failed && !next.busy : failed}
            busy={busy}
            retry={retry}
            now={now}
            loadPhotos={loadPhotos}
            onAnswer={answer}
            onPhotosFailed={gone}
            onBack={back}
            onMore={() => setWalk((w) => w && { ...w, free: true, saved: false })}
            onClose={close}
          />
        )}
      </>
    ),
  };
}

/** /label/?alerts=1 opens the first alert; the address is then the page's own again, so a reload does not open it anew. */
function OpenedByAddress({ open }: { open: () => void }) {
  const asked = useSearchParams().has("alerts");
  useEffect(() => {
    if (!asked) return;
    window.history.replaceState(null, "", window.location.pathname);
    open();
  }, [asked, open]);
  return null;
}
