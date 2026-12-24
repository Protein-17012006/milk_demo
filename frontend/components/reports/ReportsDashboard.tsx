"use client";

// The Dashboard: one list that answers "what is short, and what happened today and yesterday", a line for each product.
// Everything else is one press away, where people look for it: a product's story in its row, a day's changes in the heading
// of the day, the whole period in the card under the shelf.

import React, { useCallback, useMemo, useState } from "react";
import { createApiClient } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { categoryOptionsFrom } from "@/lib/category-ui";
import { accuracyText } from "@/lib/changes";
import { readBackTo } from "@/lib/day-strip";
import { SHELF_ID } from "@/lib/links";
import { DEFAULT_DAYS, noChangeText, openingDays } from "@/lib/over-time";
import { readStamp } from "@/lib/read-turn";
import { readingOf, shelfHeading } from "@/lib/reading-line";
import { listReliability } from "@/lib/reliability-ui";
import { shelfDays } from "@/lib/shelf-days";
import { shownRows } from "@/lib/shelf-list";
import { shelfNote } from "@/lib/shelf-notes";
import { useNow } from "@/lib/use-now";
import { useRead } from "@/lib/use-read";
import { LIVE_REFRESH_MS } from "@/lib/config";
import { CHANGES_LIMIT, useShelf, useShelfChanges, useShelfRows } from "@/lib/use-shelf";
import { ProductWindow } from "@/components/category/ProductWindow";
import { useFadeOnChange } from "@/components/common/news";
import { ProductRowsLoading } from "@/components/common/ProductRow";
import { ReadingLine } from "@/components/common/ReadingLine";
import { ShelfList } from "@/components/common/ShelfList";
import { useShelfPhoto } from "@/components/common/ShelfPhoto";
import { ShelfSummary } from "@/components/common/ShelfSummary";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { LoadFailed } from "@/components/ui/Notice";
import { Page } from "@/components/ui/Page";
import { AllChanges } from "./AllChanges";
import { DayButtons, DayCells, DayHeadings } from "./DayColumns";
import { HowNumbersAreMade } from "./HowNumbersAreMade";
import { useAlertWalk } from "./useAlertWalk";
import { WholePeriod } from "./WholePeriod";

/** The window of every change: the day it opens at, and which changes it goes through. */
interface Listed {
  day: string;
  days: number;
  category: string;
}

export function ReportsDashboard() {
  const { isApproved, getIdToken, user } = useAuth();
  const team = (user?.groups ?? []).some((g) => g === "team_admin" || g === "field_team");
  const api = useMemo(() => createApiClient(getIdToken), [getIdToken]);
  const shelf = useShelf();
  const changes = useShelfChanges();
  const { rows: plan } = useShelfRows();
  const now = useNow();
  const photo = useShelfPhoto(now);
  const [chosenDays, setDays] = useState<number | null>(null);
  const [category, setCategory] = useState("");
  const [allRows, setAllRows] = useState(false);
  const [listed, setListed] = useState<Listed | null>(null);

  const data = shelf.data;
  const failed = shelf.failed && !data;
  const reading = data ? readingOf(data.displays, now, { asOf: data.as_of }) : null;
  const readAt = reading?.at ?? null;
  const old = reading?.old ?? false;
  const heading = plan === null ? "The shelf" : shelfHeading(old);
  const days = chosenDays ?? openingDays(readAt, now);
  const categories = useMemo(() => categoryOptionsFrom(data?.items.map((p) => p.category) ?? []).slice(1), [data]);

  // Everything but the shelf is read again when the shelf has a reading newer than the one the page opened with. A list
  // that another page read over a minute ago is being read again now: the page opens with that answer, so that opening it
  // reads each thing once.
  const [openedAt] = useState(() => Date.now());
  const answered = shelf.failed || (data !== null && shelf.loadedAt > openedAt - LIVE_REFRESH_MS);
  const [firstReading, setFirstReading] = useState<string | null>(null);
  if (reading && answered && firstReading === null) setFirstReading(reading.at ?? "");
  const stamp = readStamp(readAt && firstReading !== null && readAt !== firstReading ? readAt : "", now);

  // which period to open with is known once the time of the last reading is
  const kpi = useRead(isApproved && answered ? `${days}|${category}` : null, stamp, () => api.getKpi({ days, category: category || undefined }));
  // of every category, whatever the period below is set to: it also says on which days the shelf was measured
  const shares = useRead(isApproved ? "shares" : null, stamp, () => api.getTrends("osa", { days: DEFAULT_DAYS }));
  const alerts = useAlertWalk({ api, approved: isApproved, team, now, stamp, onAnswered: kpi.reload });

  const newest = changes.data;
  /** Whether anybody measured the shelf on one of the last 14 days; undefined when that is not known. */
  const measuredOn = useCallback(
    (day: string) => {
      if (day === readAt?.slice(0, 10)) return true; // the book of a day follows its last reading by a few minutes
      const point = shares.data?.points.find((p) => p.t === day);
      return point && point.value !== null;
    },
    [shares.data, readAt]
  );
  const columns = useMemo(
    () => shelfDays(readAt, now, measuredOn, readBackTo(newest?.items ?? [], Boolean(newest?.next_cursor), DEFAULT_DAYS)),
    [readAt, now, measuredOn, newest]
  );
  // a day without a change is not called quiet before it is known that it was measured
  const known = newest && (shares.data || shares.failed) ? newest.items : changes.failed && !newest ? null : undefined;
  // one press asks for everything that failed, whichever part it stands beside
  const retry = () => {
    if (shelf.failed) void shelf.reload();
    if (changes.failed) void changes.reload();
    for (const read of [kpi, shares]) if (read.failed) read.reload();
    alerts.retry();
  };
  const openDay = (day: string) => setListed({ day, days: DEFAULT_DAYS, category: "" });

  const { rows, hidden, long } = shownRows(plan ?? [], allRows);
  const reliability = listReliability((plan ?? []).map((r) => r.badge));
  // what the numbers of the period say belongs to a window only when it shows the same changes
  const same = listed?.days === days && listed.category === category;
  const line = useFadeOnChange<HTMLDivElement>(readAt);
  const empty = plan !== null && plan.length === 0;

  return (
    <Page
      title="Dashboard"
      // a list that could not be read has no time to say; the shelf says it failed
      line={failed ? undefined : <div ref={line}><ReadingLine reading={reading} /></div>}
      action={alerts.link}
    >
      {photo.rest}
      {alerts.failed && !failed && <LoadFailed what="The alerts" onRetry={retry} busy={alerts.busy} />}
      <Card
        id={SHELF_ID}
        tabIndex={-1}
        data-shelf-card="all"
        data-shelf-events
        title={heading}
        note={failed || empty ? null : <ShelfSummary plan={plan} readAt={readAt} />}
        action={photo.button}
        flush
        className="overflow-hidden outline-none @container"
      >
        {plan === null ? (
          failed ? (
            <div className="p-5">
              <LoadFailed what="The shelf" onRetry={retry} busy={shelf.busy} />
            </div>
          ) : (
            <ProductRowsLoading />
          )
        ) : empty ? (
          <p data-shelf-message className="px-5 py-6 text-body text-[var(--text-muted)]">
            No shelf plan yet. An administrator sets it in Settings.
          </p>
        ) : (
          <>
            {columns.length > 0 && <DayHeadings days={columns} onOpen={openDay} />}
            {changes.failed && !newest && (
              <div className="border-b border-[var(--border-subtle)] px-5 py-3">
                <LoadFailed what="The changes" onRetry={retry} busy={changes.busy} />
              </div>
            )}
            <ShelfList
              plan={plan}
              rows={rows}
              readAt={readAt}
              old={old}
              note={(row) => shelfNote(row, newest?.items ?? [], readAt, now)}
              days={columns.length > 0 ? (row) => <DayCells row={row} days={columns} changes={known} /> : undefined}
            />
            {long && (
              <div className="border-t border-[var(--border-subtle)] px-5 py-1.5">
                <Button kind="quiet" size={32} onClick={() => setAllRows(!allRows)} className="-ml-3">
                  {allRows ? "Show fewer products" : `Show ${hidden} more in stock`}
                </Button>
              </div>
            )}
            {columns.length > 0 && <DayButtons days={columns} onOpen={openDay} />}
            {reliability && (
              <p data-list-reliability className="border-t border-[var(--border-subtle)] px-5 py-2 text-note text-[var(--text-muted)]">
                {reliability}
              </p>
            )}
          </>
        )}
      </Card>

      <WholePeriod
        api={api}
        days={days}
        onDays={setDays}
        category={category}
        onCategory={setCategory}
        categories={categories}
        kpi={kpi}
        onRetry={retry}
        shares={shares}
        newest={newest}
        newestStamp={String(changes.loadedAt)}
        stamp={stamp}
        onDay={(day) => setListed({ day, days, category })}
        lastReading={data ? readAt : undefined}
        now={now}
        requestExport={api.exportCsvLink}
      />
      <HowNumbersAreMade />

      {listed && (
        <AllChanges
          at={listed.day}
          measured={measuredOn}
          first={listed.days === DEFAULT_DAYS && !listed.category ? (newest ?? undefined) : undefined}
          rows={plan}
          category={listed.category}
          load={(kind, cursor) => api.getShelfEvents({ days: listed.days, category: listed.category || undefined, kind, limit: CHANGES_LIMIT, cursor })}
          now={now}
          accuracy={same ? accuracyText(kpi.data?.alert_accuracy) : null}
          empty={noChangeText(same ? (kpi.data ?? null) : null, listed.days, readAt, now)}
          onPhotos={alerts.openOne}
          onClose={() => setListed(null)}
        />
      )}
      {alerts.rest}
      <ProductWindow />
    </Page>
  );
}
