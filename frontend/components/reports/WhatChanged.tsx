"use client";

// "What changed": a column beside the shelf with the changes of the last day that was read and, in short, of the day before
// it; or with those of the one day chosen in the day book. Here are also the team's alerts to confirm, and the windows
// both open. Each change is tied to its product's bay on the shelf.

import React, { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { ApiError, type ApiKpiResponse, type ApiShelfEvent, type ApiShelfEventsResponse, type ShelfVerdict, type createApiClient } from "@/lib/api";
import { answeredCount, changeId, joinQueue, latestVerdict, mergeAlerts, withAnswers } from "@/lib/alert-walk";
import { accuracyText, foldEvents, openFolds, tallies, unitsSince } from "@/lib/changes";
import { dayHeading, quietText, type Slot } from "@/lib/day-strip";
import { CHANGES_ID } from "@/lib/links";
import { emptyPeriodText, noChangeText } from "@/lib/over-time";
import { NONE_RATED } from "@/lib/reliability-ui";
import { ALERTS_QUERY, alertsText, alertsToConfirm } from "@/lib/team-work";
import type { ShelfNowRow } from "@/lib/shelf-now";
import { unitPicture, type UnitPicture } from "@/lib/unit-picture";
import type { Changes } from "@/lib/use-changes";
import { useRead } from "@/lib/use-read";
import { Button, FOCUS } from "@/components/ui/Button";
import { LoadFailed } from "@/components/ui/Notice";
import { AllChanges, ChangesLoading } from "./AllChanges";
import { ChangePhotos } from "./ChangePhotos";
import { ChangeLine } from "./ChangeLine";
import { allUnrated } from "./ChangeRow";
import { FRAME_APART, pointing, type Pointed } from "./pointing";
import { FLAT, SQUARE, WORDS } from "./ShelfParts";

/** Lines on show before "Show all", and where the day before stands under them; one more than this is shown too. So the
 * day book stays in sight on a day with many changes. */
const SHOWN = 8;
const SHOWN_OF_TWO = 6;

interface WhatChangedProps {
  api: ReturnType<typeof createApiClient>;
  approved: boolean;
  team: boolean;
  days: number;
  /** "" for every category. */
  category: string;
  /** Moves when the shelf has a newer reading: the alerts are read again. */
  stamp: string;
  changes: Changes;
  /** Every place of the period, and the changes of each. */
  slots: Slot[];
  bySlot: Map<string, ApiShelfEvent[]>;
  /** The place chosen in the day book; null for the last day that was read. */
  picked: Slot | null;
  onPick: (key: string | null) => void;
  /** Whether anybody measured at a place; undefined when that is not known. */
  measured: (key: string) => boolean | undefined;
  /** The period has no reading at all: one sentence is enough. */
  brief: boolean;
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
  pointed: Pointed | null;
  onPoint: (to: Pointed | null) => void;
  /** The change whose bay was called into sight. */
  called: Pointed | null;
  onCall: (to: Pointed | null) => void;
}

/** The day a place is of: an hour of today, "20261218-06", too. */
const dayOf = (slot: Slot): string => slot.key.replace(/^(\d{4})(\d\d)(\d\d)-\d\d$/, "$1-$2-$3");

/** The window of photos: one change, or a walk through the alerts to confirm. */
interface Viewer {
  queue: ApiShelfEvent[];
  index: number;
  walking: boolean;
}

export function WhatChanged({ api, approved, team, days, category, stamp, now, kpi, lastReading, onAnswered, changes, slots, bySlot, picked, onPick, measured, brief, ...shelf }: WhatChangedProps) {
  const query = { days, category: category || undefined };
  // The alerts do not follow the filters: an alert waits whatever the page is set to show.
  const alerts = useRead(approved && team ? "alerts" : null, stamp, () => api.getShelfEvents(ALERTS_QUERY));
  const [given, setGiven] = useState<Record<string, ShelfVerdict>>({});
  const [viewer, setViewer] = useState<Viewer | null>(null);
  const [allOpen, setAllOpen] = useState(false);
  const [whole, setWhole] = useState<string | null>(null); // the place whose every line is on show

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

  const items = changes.items;
  const showStore = new Set(items?.map((e) => e.store_id)).size > 1;

  // Without a choice: the last day that was read, or the whole of today's hours, and the calendar day before it.
  const lastDay = lastReading?.slice(0, 10) ?? "";
  const newest = days === 1 ? null : (slots.find((s) => s.key === lastDay) ?? null);
  const dayBefore = !picked && newest ? (slots[slots.indexOf(newest) - 1] ?? null) : null;
  const here = picked ?? newest;
  const list = here ? (bySlot.get(here.key) ?? []) : (items ?? []);
  // the oldest place read so far may lack some of its changes, those before it lack them all
  const partly = (slot: Slot | null) => changes.readBack !== null && (slot === null || slot.key <= changes.readBack);
  const folds = foldEvents(list);
  const room = dayBefore ? SHOWN_OF_TWO : SHOWN;
  const shown = folds.length > room + 1 && whole !== (here?.key ?? "") ? folds.slice(0, room) : folds;
  const growing = openFolds(folds, partly(here));
  const onShelf = new Set(shelf.bays.map((b) => b.skuId));
  const rated = !allUnrated(folds.map((f) => f.head));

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

  const at = here ? slots.indexOf(here) : -1;
  const step = (to: number) => (slots[to] && !slots[to].ahead ? slots[to] : null);
  const arrow = (label: string, to: Slot | null, Shape: typeof ChevronLeft) => (
    <button
      type="button"
      aria-label={to ? `${label}, ${to.name}` : label}
      disabled={!to}
      onClick={() => to && onPick(to.key)}
      className={`flex h-7 w-8 cursor-pointer items-center justify-center border border-[var(--field)] text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:cursor-default disabled:opacity-40 max-md:h-10 max-md:w-11 ${FOCUS}`}
    >
      <Shape aria-hidden="true" className="h-4 w-4" />
    </button>
  );
  const unit = days === 1 ? "Hour" : "Day";
  // the last reading is older than the period: that much is known before the numbers are in
  const none = (lastDay < dayOf(slots[0]) ? emptyPeriodText : noChangeText)(kpi, days, lastReading, now);

  const alertsLink = waiting.length > 0 && (
    <button type="button" data-alerts-waiting onClick={() => setViewer({ queue: waiting, index: 0, walking: true })} className={`whitespace-nowrap ${WORDS}`}>
      {alertsText({ n: waiting.length, more })}
    </button>
  );
  const allLink = (
    <button type="button" disabled={!approved} onClick={() => setAllOpen(true)} className={`whitespace-nowrap ${WORDS}`}>
      All changes
    </button>
  );
  const title = (
    <h2 aria-live="polite" className="whitespace-nowrap text-number font-semibold tracking-[-0.01em] text-[var(--text-primary)]">
      What changed{picked && <span data-chosen-day={picked.key}> {picked.span}</span>}
    </h2>
  );
  const quiet = "border-b-[1.5px] border-[var(--steel)] py-3 text-body text-[var(--text-secondary)]";
  // a place that is still being read back to says nothing yet
  const waitingFor = (slot: Slot | null) => partly(slot) && changes.older.busy;
  const olderFailed = changes.older.failed && (partly(here) || (dayBefore !== null && partly(dayBefore)));
  // the way from two quiet days to the last one with a change
  const before = !picked && newest && list.length === 0 && !bySlot.get(dayBefore?.key ?? "") ? slots.slice(0, at).findLast((s) => bySlot.has(s.key)) : undefined;

  return (
    <section id={CHANGES_ID} data-shelf-events className={`min-w-0 scroll-mt-4 ${brief ? "" : "xl:sticky xl:top-5 xl:self-start"}`}>
      {brief ? (
        <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
          {title}
          <p data-period-quiet className="min-w-0 text-body text-[var(--text-secondary)]">{none}</p>
          <span className="ml-auto flex gap-x-6 max-md:ml-0">
            {alertsLink}
            {allLink}
          </span>
        </div>
      ) : (
        <>
          <div className="flex min-h-7 flex-wrap items-start justify-between gap-x-3 max-md:items-center">
            {title}
            {alertsLink}
          </div>
          <div className="flex min-h-5 items-center justify-between gap-x-4">
            {picked ? (
              <span className="flex items-center">
                {arrow(`${unit} before`, step(at - 1), ChevronLeft)}
                <span className="-ml-px">{arrow(`${unit} after`, step(at + 1), ChevronRight)}</span>
                <button type="button" data-day-back onClick={() => onPick(null)} className={`ml-4 whitespace-nowrap ${WORDS}`}>
                  {days === 1 ? "Back to the whole day" : "Back to the latest"}
                </button>
              </span>
            ) : (
              <h3 data-changes-of className="text-body text-[var(--text-secondary)]">
                {days === 1 ? dayHeading(dayOf(slots[0]), now) : newest ? dayHeading(newest.key, now) : ""}
              </h3>
            )}
            {allLink}
          </div>
        </>
      )}

      {alerts.failed && !alerts.data && <LoadFailed what="The alerts" onRetry={alerts.reload} busy={alerts.busy} className={`mt-3 ${FLAT}`} />}
      {next.failed && <LoadFailed what="The alerts" onRetry={next.reload} busy={next.busy} className={`mt-3 ${FLAT}`} />}

      {brief ? null : !items ? (
        changes.failed ? (
          <LoadFailed what="The changes" onRetry={changes.reload} busy={changes.busy} className={`mt-3 ${FLAT}`} />
        ) : (
          <ChangesLoading rows={6} />
        )
      ) : (
        <>
          {folds.length > 0 ? (
            <ul className="mt-1.5">
              {shown.map((fold) => {
                const { sku_id: sku } = fold.head;
                const change = changeId(fold.head);
                const isCalled = shelf.called?.change === change;
                const bay = shelf.bays.find((b) => b.skuId === sku) ?? null;
                return (
                  <ChangeLine
                    key={change}
                    fold={fold}
                    open={growing.has(fold)}
                    since={unitsSince(fold.head, bay, changes.every)}
                    showStore={showStore}
                    rated={rated && !onShelf.has(sku)}
                    picture={shelf.pictures.get(sku) ?? unitPicture({})}
                    bay={bay}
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
          ) : (
            !waitingFor(here) && (
              <p data-day-quiet className={`mt-2 ${quiet}`}>
                {here && !(partly(here) && changes.older.failed) ? quietText(here, measured(here.key), category) : here ? `The changes ${here.span} are not read yet.` : none}
              </p>
            )
          )}
          {shown.length < folds.length && (
            <button type="button" onClick={() => setWhole(here?.key ?? "")} className={`mt-2 ${WORDS}`}>
              Show all {folds.length} lines
            </button>
          )}
          {waitingFor(here) && <ChangesLoading rows={2} />}

          {dayBefore && (
            <DayBefore
              slot={dayBefore}
              now={now}
              items={bySlot.get(dayBefore.key) ?? []}
              quiet={quietText(dayBefore, measured(dayBefore.key), category)}
              unmeasured={measured(dayBefore.key) === false}
              partly={partly(dayBefore)}
              pointed={shelf.pointed}
              onPoint={shelf.onPoint}
              onOpen={() => onPick(dayBefore.key)}
            />
          )}
          {before && (
            <button type="button" data-last-change onClick={() => onPick(before.key)} className={`mt-2 ${WORDS}`}>
              See what changed {before.span}
            </button>
          )}

          {olderFailed ? (
            <LoadFailed what="The earlier changes" onRetry={changes.older.load} busy={changes.older.busy} className={`mt-3 ${FLAT}`} />
          ) : (
            (partly(here) || (dayBefore !== null && partly(dayBefore))) &&
            !waitingFor(here) && (
              <Button size={32} busy={changes.older.busy} data-changes-more onClick={changes.older.load} className={`mt-3 ${SQUARE}`}>
                Read earlier changes
              </Button>
            )
          )}
          {folds.length > 0 && !rated && shelf.bays.length === 0 && <p className="pt-2 text-note text-[var(--text-muted)]">{NONE_RATED}</p>}
        </>
      )}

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

interface DayBeforeProps {
  slot: Slot;
  now: Date;
  items: ApiShelfEvent[];
  quiet: string;
  unmeasured: boolean;
  /** Not every change of that day is read. */
  partly: boolean;
  pointed: Pointed | null;
  onPoint: (to: Pointed | null) => void;
  onOpen: () => void;
}

/** The day before in short: one line for each product, with how often. The heading opens the day. */
function DayBefore({ slot, now, items, quiet, unmeasured, partly, pointed, onPoint, onOpen }: DayBeforeProps) {
  const lines = tallies(items);
  const shown = lines.length > SHOWN_OF_TWO + 1 ? lines.slice(0, SHOWN_OF_TWO) : lines;
  return (
    <div data-day-before={slot.key} className="pt-2">
      <h3 className="flex items-baseline gap-x-3 text-body text-[var(--text-secondary)]">
        <button type="button" onClick={onOpen} title={`See every change ${slot.span}`} className={WORDS}>
          {dayHeading(slot.key, now)}
        </button>
        {lines.length === 0 && <span data-day-quiet>{partly ? "not read yet" : unmeasured ? "not measured" : quiet}</span>}
      </h3>
      {shown.length > 0 && (
        <ul className="mt-1">
          {shown.map((line) => {
            const change = `${slot.key}|${line.skuId}`;
            return (
              <li
                key={line.skuId}
                data-change
                data-day-line={line.name}
                data-on={(pointed?.sku === line.skuId && (pointed.change ?? change) === change) || undefined}
                className={`relative flex items-baseline justify-between gap-x-4 py-px text-note leading-[1.35] after:-top-px! after:-bottom-px! ${FRAME_APART}`}
                {...pointing({ sku: line.skuId, change }, onPoint)}
              >
                <span className="min-w-0 text-[var(--text-secondary)]">{line.name}</span>
                <span className="shrink-0 whitespace-nowrap text-right font-medium text-[var(--text-primary)]">{line.words.join(", ")}</span>
              </li>
            );
          })}
        </ul>
      )}
      {shown.length < lines.length && (
        <button type="button" onClick={onOpen} className={`mt-1.5 ${WORDS}`}>
          and {lines.length - shown.length} more products
        </button>
      )}
      {partly && lines.length > 0 && <p className="pt-1 text-note text-[var(--text-muted)]">More changed {slot.span} than is read so far.</p>}
    </div>
  );
}
