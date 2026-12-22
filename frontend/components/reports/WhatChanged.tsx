"use client";

// "What changed": the newest changes of the shelf, the team's alerts to confirm, and the windows both open.

import React, { useEffect, useRef, useState } from "react";
import type { ApiAlertAccuracy, ApiShelfEvent, ShelfVerdict, createApiClient } from "@/lib/api";
import { accuracyText, foldEvents } from "@/lib/changes";
import { CHANGES_ID } from "@/lib/links";
import { ALERTS_QUERY, alertsText, alertsToConfirm } from "@/lib/team-work";
import { useRead } from "@/lib/use-read";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { LoadFailed } from "@/components/ui/Notice";
import { AllChanges, ChangesLoading } from "./AllChanges";
import { ChangePhotos } from "./ChangePhotos";
import { allUnrated, changeId, ChangeRow, NONE_RATED } from "./ChangeRow";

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
  accuracy: ApiAlertAccuracy | undefined;
  /** An answer was saved: the accuracy has moved. */
  onAnswered: () => void;
}

/** The window of photos: one change, or a walk through the alerts to confirm. */
interface Viewer {
  queue: ApiShelfEvent[];
  index: number;
  walking: boolean;
  /** Older alerts exist past the ones counted. */
  more: boolean;
}

export function WhatChanged({ api, approved, team, days, category, stamp, now, accuracy, onAnswered }: WhatChangedProps) {
  const query = { days, category: category || undefined };
  const changes = useRead(approved ? `${days}|${category}` : null, stamp, () => api.getShelfEvents({ ...query, limit: 20 }));
  // The alerts do not follow the filters: an alert waits whatever the page is set to show.
  const alerts = useRead(approved && team ? "alerts" : null, stamp, () => api.getShelfEvents(ALERTS_QUERY));
  const [given, setGiven] = useState<Record<string, ShelfVerdict>>({});
  const [viewer, setViewer] = useState<Viewer | null>(null);
  const [allOpen, setAllOpen] = useState(false);

  const verdictOf = (e: ApiShelfEvent) => given[changeId(e)] ?? e.verdict;
  const waiting = alertsToConfirm((alerts.data?.items ?? []).map((e) => ({ ...e, verdict: verdictOf(e) })));
  const more = Boolean(alerts.data?.next_cursor);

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

  const openOne = (e: ApiShelfEvent) => setViewer({ queue: [e], index: 0, walking: false, more: false });
  const current = viewer?.queue[viewer.index] ?? null;

  const answer = async (verdict: ShelfVerdict) => {
    if (!current) return;
    await api.saveShelfEventVerdict(current.store_id, current.event_key, verdict);
    setGiven((g) => ({ ...g, [changeId(current)]: verdict }));
    alerts.reload();
    onAnswered();
    setViewer((v) => {
      // closed, or another change opened, while the answer was on its way
      if (!v || !v.walking || v.queue[v.index] !== current) return v;
      // past the last one counted there may be older alerts, so the window cannot say all are confirmed
      if (v.index + 1 >= v.queue.length && v.more) return null;
      return { ...v, index: v.index + 1 };
    });
  };

  return (
    <Card
      id={CHANGES_ID}
      data-shelf-events
      className="scroll-mt-4"
      title="What changed"
      flush
      action={
        waiting.length > 0 && (
          <Button
            kind="quiet"
            size={32}
            data-alerts-waiting
            onClick={() => setViewer({ queue: waiting, index: 0, walking: true, more })}
            className="-mr-3 -mt-1"
          >
            {alertsText({ n: waiting.length, more })}
          </Button>
        )
      }
    >
      {alerts.failed && !alerts.data && (
        <div className="px-5 pt-3">
          <LoadFailed what="The alerts" onRetry={alerts.reload} busy={alerts.busy} />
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
          <p className="py-6 text-body text-[var(--text-muted)]">No change in this period.</p>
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
          accuracy={accuracyText(accuracy)}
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
          verdict={current ? verdictOf(current) : undefined}
          answered={accuracy?.n}
          loadPhotos={api.getShelfEventPhotos}
          onAnswer={answer}
          onClose={() => setViewer(null)}
        />
      )}
    </Card>
  );
}
