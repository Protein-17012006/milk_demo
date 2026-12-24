"use client";

// The team's alerts to confirm, and the window of one change's photos. The link opens the first alert, each answer the
// next; so does /dashboard/?alerts=1, the address Home leads to. A change opened from a day's list uses the same window.

import React, { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ChevronRight } from "lucide-react";
import { ApiError, type ApiShelfEvent, type ApiShelfEventsResponse, type ShelfVerdict, type createApiClient } from "@/lib/api";
import { answeredCount, joinQueue, latestVerdict, mergeAlerts, withAnswers } from "@/lib/alert-walk";
import { returnHome } from "@/lib/home-work";
import { ALERTS_QUERY, alertsText, alertsToConfirm } from "@/lib/team-work";
import { useRead } from "@/lib/use-read";
import { useAnswers } from "@/lib/use-shelf";
import { atPlace } from "@/lib/window-places";
import { Button } from "@/components/ui/Button";
import { ChangePhotos } from "./ChangePhotos";

interface Asked {
  api: ReturnType<typeof createApiClient>;
  approved: boolean;
  team: boolean;
  now: Date;
  /** Moves when the shelf has a newer reading: the alerts are read again. */
  stamp: string;
  /** Answers were saved and their window is closed: how often alerts are right has moved. */
  onAnswered: () => void;
}

/** The window of photos: one change, or a walk through the alerts to confirm. */
interface Viewer {
  queue: ApiShelfEvent[];
  index: number;
  walking: boolean;
  /** A line of Home opened it: closed, it goes back there. */
  fromHome?: boolean;
}

export function useAlertWalk({ api, approved, team, now, stamp, onAnswered }: Asked) {
  // The alerts do not follow the period: an alert waits whatever the page is set to show.
  const alerts = useRead(approved && team ? "alerts" : null, stamp, () => api.getShelfEvents(ALERTS_QUERY));
  const { given, keep } = useAnswers();
  const [viewer, setViewer] = useState<Viewer | null>(null);

  // Once none of the alerts read so far waits, the next page is read: older ones may still wait.
  const [older, setOlder] = useState<ApiShelfEventsResponse[]>([]);
  const latest = mergeAlerts(alerts.data?.items ?? [], older.map((p) => p.items));
  const answered = withAnswers(latest, given);
  const waiting = alertsToConfirm(answered);
  const cursor = older.length ? older[older.length - 1].next_cursor : (alerts.data?.next_cursor ?? null);
  const next = useRead(waiting.length === 0 ? cursor : null, "", () => api.getShelfEvents({ ...ALERTS_QUERY, cursor: cursor ?? undefined }));
  if (next.data && !older.includes(next.data)) setOlder([...older, next.data]);

  const joined = viewer?.walking ? joinQueue(viewer.queue, waiting) : null;
  if (viewer && joined) setViewer({ ...viewer, queue: joined });

  // The numbers are read once, when the window of the answers closes, not after each answer.
  const unread = useRef(false);
  useEffect(() => {
    if (viewer || !unread.current) return;
    unread.current = false;
    onAnswered();
  }, [viewer, given, onAnswered]); // given: an answer can arrive after its window was closed

  const walk = useCallback(() => setViewer({ queue: [], index: 0, walking: true }), []);
  const walkFromHome = useCallback(() => setViewer({ queue: [], index: 0, walking: true, fromHome: true }), []);
  const openOne = useCallback((e: ApiShelfEvent) => setViewer({ queue: [e], index: 0, walking: false }), []);
  const current = viewer?.queue[viewer.index] ?? null;

  // not when the window was closed, or another change opened, while an answer was on its way
  const goOn = (from: ApiShelfEvent) =>
    setViewer((v) => (v?.walking && v.queue[v.index] === from ? { ...v, index: v.index + 1 } : v));

  // A new shelf plan works the last days out again, and an alert can be gone from them: the walk goes on without it.
  const gone = (error: unknown, event: ApiShelfEvent): boolean => {
    if (!(error instanceof ApiError) || error.code !== "EVENT_NOT_FOUND") return false;
    alerts.reload();
    goOn(event);
    return true;
  };

  const answer = async (verdict: ShelfVerdict) => {
    if (!current) return;
    try {
      await api.saveShelfEventVerdict(current.store_id, current.event_key, verdict);
    } catch (error) {
      if (viewer?.walking && gone(error, current)) return false; // nothing was saved, and the window must not say so
      throw error;
    }
    unread.current = true;
    keep(current, verdict);
    alerts.reload();
    goOn(current);
  };

  // what the walk waits for while it has no alert to show: the first page, or an older one
  const unreadPage = alerts.data ? (cursor ? next : null) : alerts;

  const retry = () => {
    if (alerts.failed) alerts.reload();
    if (next.failed) next.reload();
  };

  return {
    openOne,
    /** Reads again what could not be read. */
    retry,
    link: waiting.length > 0 && (
      <Button data-alerts-waiting onClick={walk}>
        {alertsText({ n: waiting.length, more: cursor !== null })}
        <ChevronRight aria-hidden="true" className="-mr-1 h-4 w-4 text-[var(--text-muted)]" strokeWidth={1.9} />
      </Button>
    ),
    failed: (alerts.failed && !alerts.data) || next.failed,
    busy: alerts.busy || next.busy,
    rest: (
      <>
        {team && (
          <Suspense>
            <OpenedByAddress open={walkFromHome} />
          </Suspense>
        )}
        {viewer && (
          <ChangePhotos
            event={current}
            place={viewer.walking ? `${viewer.index + 1} of ${viewer.queue.length}` : null}
            now={now}
            team={team}
            verdict={current ? latestVerdict(current, given, latest) : undefined}
            answered={alerts.data ? answeredCount(answered) : undefined}
            left={viewer.walking ? waiting.length : undefined}
            onBack={viewer.walking && viewer.index > 0 ? () => setViewer((v) => v && { ...v, index: Math.max(0, v.index - 1) }) : null}
            older={unreadPage ? (unreadPage.failed && !unreadPage.busy ? "failed" : "reading") : null}
            onRetryOlder={unreadPage?.reload ?? (() => {})}
            loadPhotos={api.getShelfEventPhotos}
            onPhotosFailed={gone}
            next={viewer.walking ? (viewer.queue[viewer.index + 1] ?? null) : null}
            onAnswer={answer}
            // this page and the window's own place lie over Home; Back has left the place already
            onClose={() => void ((viewer.fromHome && returnHome("alerts", atPlace() ? 2 : 1)) || setViewer(null))}
          />
        )}
      </>
    ),
  };
}

/** /dashboard/?alerts=1 opens the first alert; the address is then the page's own again, so a reload does not open it anew. */
function OpenedByAddress({ open }: { open: () => void }) {
  const asked = useSearchParams().has("alerts");
  useEffect(() => {
    if (!asked) return;
    window.history.replaceState(null, "", window.location.pathname);
    open();
  }, [asked, open]);
  return null;
}
