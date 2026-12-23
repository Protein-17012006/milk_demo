"use client";

// "What changed": the newest changes of the shelf, the team's alerts to confirm, and the windows both open.

import React, { useEffect, useRef, useState } from "react";
import { ChevronRight } from "lucide-react";
import { ApiError, type ApiKpiResponse, type ApiShelfEvent, type ApiShelfEventsResponse, type ShelfVerdict, type createApiClient } from "@/lib/api";
import { answeredCount, changeId, joinQueue, latestVerdict, mergeAlerts, withAnswers } from "@/lib/alert-walk";
import { accuracyText, foldEvents } from "@/lib/changes";
import { CHANGES_ID } from "@/lib/links";
import { noChangeText } from "@/lib/over-time";
import { NONE_RATED } from "@/lib/reliability-ui";
import { ALERTS_QUERY, alertsText, alertsToConfirm } from "@/lib/team-work";
import { useRead } from "@/lib/use-read";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { LoadFailed } from "@/components/ui/Notice";
import { AllChanges, ChangesLoading } from "./AllChanges";
import { ChangePhotos } from "./ChangePhotos";
import { allUnrated, ChangeRow } from "./ChangeRow";

const SHOWN = 5;

interface WhatChangedProps {
  api: ReturnType<typeof createApiClient>;
  approved: boolean;
  team: boolean;
  days: number;
  /** "" for every category. */
  category: string;
  /** Moves when the shelf has a newer reading: the changes are read again. */
  stamp: string;
  now: Date;
  /** The numbers of the same choice: how often alerts were right, and whether anything was measured at all. */
  kpi: ApiKpiResponse | null;
  /** The time of the shelf's last reading, ISO in UTC+7. */
  lastReading: string | null;
  /** Answers were saved and their window is closed: the accuracy has moved. */
  onAnswered: () => void;
}

/** The window of photos: one change, or a walk through the alerts to confirm. */
interface Viewer {
  queue: ApiShelfEvent[];
  index: number;
  walking: boolean;
}

export function WhatChanged({ api, approved, team, days, category, stamp, now, kpi, lastReading, onAnswered }: WhatChangedProps) {
  const query = { days, category: category || undefined };
  const changes = useRead(approved ? `${days}|${category}` : null, stamp, () => api.getShelfEvents({ ...query, limit: 20 }));
  // The alerts do not follow the filters: an alert waits whatever the page is set to show.
  const alerts = useRead(approved && team ? "alerts" : null, stamp, () => api.getShelfEvents(ALERTS_QUERY));
  const [given, setGiven] = useState<Record<string, ShelfVerdict>>({});
  const [viewer, setViewer] = useState<Viewer | null>(null);
  const [allOpen, setAllOpen] = useState(false);

  // Once none of the alerts read so far waits, the next page is read: older ones may still wait.
  const [older, setOlder] = useState<ApiShelfEventsResponse[]>([]);
  const latest = mergeAlerts(alerts.data?.items ?? [], older.map((p) => p.items));
  const answered = withAnswers(latest, given);
  const waiting = alertsToConfirm(answered);
  const cursor = older.length ? older[older.length - 1].next_cursor : (alerts.data?.next_cursor ?? null);
  const next = useRead(waiting.length === 0 ? cursor : null, "", () => api.getShelfEvents({ ...ALERTS_QUERY, cursor: cursor ?? undefined }));
  if (next.data && !older.includes(next.data)) setOlder([...older, next.data]);
  const more = Boolean(cursor);

  const joined = viewer?.walking ? joinQueue(viewer.queue, waiting) : null;
  if (viewer && joined) setViewer({ ...viewer, queue: joined });

  // The numbers are read once, when the window of the answers closes, not after each answer.
  const unread = useRef(false);
  useEffect(() => {
    if (viewer || !unread.current) return;
    unread.current = false;
    onAnswered();
  }, [viewer, given, onAnswered]); // given: an answer can arrive after its window was closed

  const items = changes.data?.items;
  const folds = foldEvents(items ?? []).slice(0, SHOWN);
  const unrated = allUnrated(folds.map((f) => f.head));
  const showStore = new Set(items?.map((e) => e.store_id)).size > 1;

  // Home links to this card; it is at its full height only once the changes are in.
  const arrived = useRef(false);
  useEffect(() => {
    if (!items || arrived.current) return;
    arrived.current = true;
    if (window.location.hash === `#${CHANGES_ID}`) document.getElementById(CHANGES_ID)?.scrollIntoView();
  }, [items]);

  const openOne = (e: ApiShelfEvent) => setViewer({ queue: [e], index: 0, walking: false });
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

  const loadPhotos = async (storeId: string, eventKey: string) => {
    try {
      return await api.getShelfEventPhotos(storeId, eventKey);
    } catch (error) {
      if (current) gone(error, current);
      throw error;
    }
  };

  const answer = async (verdict: ShelfVerdict) => {
    if (!current) return;
    try {
      await api.saveShelfEventVerdict(current.store_id, current.event_key, verdict);
    } catch (error) {
      if (viewer?.walking && gone(error, current)) return;
      throw error;
    }
    unread.current = true;
    setGiven((g) => ({ ...g, [changeId(current)]: verdict }));
    alerts.reload();
    goOn(current);
  };

  return (
    <Card
      id={CHANGES_ID}
      data-shelf-events
      className="h-full scroll-mt-4"
      title="What changed"
      flush
      action={
        waiting.length > 0 && (
          <Button
            kind="quiet"
            size={32}
            data-alerts-waiting
            onClick={() => setViewer({ queue: waiting, index: 0, walking: true })}
            className="-mr-3"
          >
            {/* on a span: the quiet button's own colour would win on the button */}
            <span className="inline-flex items-center gap-1 text-[var(--cta-soft-text)]">
              {alertsText({ n: waiting.length, more })}
              <ChevronRight aria-hidden="true" className="h-3.5 w-3.5" />
            </span>
          </Button>
        )
      }
    >
      {alerts.failed && !alerts.data && (
        <div className="px-5 pt-3">
          <LoadFailed what="The alerts" onRetry={alerts.reload} busy={alerts.busy} />
        </div>
      )}
      {next.failed && (
        <div className="px-5 pt-3">
          <LoadFailed what="The alerts" onRetry={next.reload} busy={next.busy} />
        </div>
      )}
      <div className="px-5">
        {!items ? (
          changes.failed ? (
            <LoadFailed what="The changes" onRetry={changes.reload} busy={changes.busy} className="my-4" />
          ) : (
            <ChangesLoading rows={3} />
          )
        ) : folds.length === 0 ? (
          <p className="py-6 text-body text-[var(--text-muted)]">{noChangeText(kpi, days, lastReading, now)}</p>
        ) : (
          <>
            {unrated && <p className="pt-3 text-note text-[var(--text-muted)]">{NONE_RATED}</p>}
            <ul className="divide-y divide-[var(--border-subtle)]">
              {folds.map((fold) => (
                <ChangeRow key={changeId(fold.head)} fold={fold} now={now} showStore={showStore} unrated={unrated} onPhotos={openOne} />
              ))}
            </ul>
          </>
        )}
      </div>
      <div className="border-t border-[var(--border-subtle)] px-5 py-2.5">
        <Button kind="quiet" size={32} disabled={!approved} onClick={() => setAllOpen(true)} className="-ml-3">
          All changes
        </Button>
      </div>

      {allOpen && (
        <AllChanges
          load={(kind, cursor) => api.getShelfEvents({ ...query, kind, limit: 20, cursor })}
          now={now}
          accuracy={accuracyText(kpi?.alert_accuracy)}
          empty={noChangeText(kpi, days, lastReading, now)}
          onPhotos={openOne}
          onClose={() => setAllOpen(false)}
        />
      )}
      {viewer && (
        <ChangePhotos
          event={current}
          place={viewer.walking ? `${viewer.index + 1} of ${viewer.queue.length}` : null}
          now={now}
          team={team}
          verdict={current ? latestVerdict(current, given, latest) : undefined}
          answered={alerts.data ? answeredCount(answered) : undefined}
          older={cursor ? (next.failed ? "failed" : "reading") : null}
          onRetryOlder={next.reload}
          loadPhotos={loadPhotos}
          onAnswer={answer}
          onClose={() => setViewer(null)}
        />
      )}
    </Card>
  );
}
