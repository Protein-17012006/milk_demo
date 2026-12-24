"use client";

// "What changed": a column beside the shelf with the newest changes, the team's alerts to confirm, and the windows
// both open. Each change is tied to its product's bay on the shelf.

import React, { useEffect, useRef, useState } from "react";
import { ApiError, type ApiKpiResponse, type ApiShelfEvent, type ApiShelfEventsResponse, type ShelfVerdict, type createApiClient } from "@/lib/api";
import { answeredCount, changeId, joinQueue, latestVerdict, mergeAlerts, withAnswers } from "@/lib/alert-walk";
import { accuracyText, foldEvents } from "@/lib/changes";
import { CHANGES_ID } from "@/lib/links";
import { choiceText, noChangeText } from "@/lib/over-time";
import { NONE_RATED } from "@/lib/reliability-ui";
import { ALERTS_QUERY, alertsText, alertsToConfirm } from "@/lib/team-work";
import { shelfSize } from "@/lib/shelf-bay";
import type { ShelfNowRow } from "@/lib/shelf-now";
import { unitPicture, type UnitPicture } from "@/lib/unit-picture";
import { useRead } from "@/lib/use-read";
import { LoadFailed } from "@/components/ui/Notice";
import { AllChanges, ChangesLoading } from "./AllChanges";
import { ChangePhotos } from "./ChangePhotos";
import { ChangeLine } from "./ChangeLine";
import { allUnrated } from "./ChangeRow";
import type { Pointed } from "./pointing";
import { WORDS } from "./ShelfParts";

/** Changes on show; beside a long shelf there is room for more. */
const SHOWN = 5;
const SHOWN_LONG = 9;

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
  /** The shelf beside the list: the bays of the plan, whether they are old, and the picture of every known product. */
  bays: ShelfNowRow[];
  old: boolean;
  pictures: Map<string, UnitPicture>;
  /** The shelf already says that no product is rated. */
  unratedSaid: boolean;
  pointed: Pointed | null;
  onPoint: (to: Pointed | null) => void;
  /** The change whose bay was called into sight. */
  called: Pointed | null;
  onCall: (to: Pointed | null) => void;
}

/** The window of photos: one change, or a walk through the alerts to confirm. */
interface Viewer {
  queue: ApiShelfEvent[];
  index: number;
  walking: boolean;
}

export function WhatChanged({ api, approved, team, days, category, stamp, now, kpi, lastReading, onAnswered, ...shelf }: WhatChangedProps) {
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
  const folds = foldEvents(items ?? []).slice(0, shelfSize(shelf.bays.length) === "close" ? SHOWN_LONG : SHOWN);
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
    <section id={CHANGES_ID} data-shelf-events className="min-w-0 scroll-mt-4 xl:sticky xl:top-5 xl:self-start">
      <div className="flex min-h-12 items-start justify-between gap-x-4">
        <div className="min-w-0">
          <h2 className="text-number font-semibold tracking-[-0.01em] text-[var(--text-primary)]">What changed</h2>
          <p data-changes-of className="mt-0.5 text-body text-[var(--text-secondary)]">
            {choiceText(days, category)}
          </p>
        </div>
        {waiting.length > 0 && (
          <button type="button" data-alerts-waiting onClick={() => setViewer({ queue: waiting, index: 0, walking: true })} className={`mt-0.5 whitespace-nowrap ${WORDS}`}>
            {alertsText({ n: waiting.length, more })}
          </button>
        )}
      </div>

      {alerts.failed && !alerts.data && <LoadFailed what="The alerts" onRetry={alerts.reload} busy={alerts.busy} className="mt-3 rounded-none!" />}
      {next.failed && <LoadFailed what="The alerts" onRetry={next.reload} busy={next.busy} className="mt-3 rounded-none!" />}

      {!items ? (
        changes.failed ? (
          <LoadFailed what="The changes" onRetry={changes.reload} busy={changes.busy} className="mt-3 rounded-none!" />
        ) : (
          <ChangesLoading rows={3} />
        )
      ) : folds.length === 0 ? (
        <p className="border-b-[1.5px] border-[var(--steel)] py-6 text-body text-[var(--text-muted)]">{noChangeText(kpi, days, lastReading, now)}</p>
      ) : (
        <ul className="mt-2 md:mt-3">
          {folds.map((fold) => {
            const { sku_id: sku } = fold.head;
            const change = changeId(fold.head);
            const isCalled = shelf.called?.change === change;
            return (
              <ChangeLine
                key={change}
                fold={fold}
                now={now}
                showStore={showStore}
                unrated={unrated}
                picture={shelf.pictures.get(sku) ?? unitPicture({})}
                bay={shelf.bays.find((b) => b.skuId === sku) ?? null}
                old={shelf.old}
                on={shelf.pointed?.sku === sku && (shelf.pointed.change ?? change) === change}
                called={isCalled}
                onPoint={shelf.onPoint}
                onCall={() => shelf.onCall(isCalled ? null : { sku, change })}
                onPhotos={openOne}
              />
            );
          })}
        </ul>
      )}
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 pt-2.5">
        <button type="button" disabled={!approved} onClick={() => setAllOpen(true)} className={WORDS}>
          All changes
        </button>
        {unrated && !shelf.unratedSaid && <p className="text-note text-[var(--text-muted)]">{NONE_RATED}</p>}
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
    </section>
  );
}
