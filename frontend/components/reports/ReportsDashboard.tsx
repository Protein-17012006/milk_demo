"use client";

// The Dashboard: one shelf that answers "what is short, and what happened today and yesterday", a line for each product.
// Everything else is one press away, where people look for it: a product's story in its row, a day's changes in the heading
// of the day, the whole period in the sentence under the shelf.

import React, { useCallback, useMemo, useState } from "react";
import { createApiClient } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { categoryOptionsFrom } from "@/lib/category-ui";
import { accuracyText } from "@/lib/changes";
import { readBackTo } from "@/lib/day-strip";
import { SHELF_ID } from "@/lib/links";
import { DEFAULT_DAYS, noChangeText, openingDays } from "@/lib/over-time";
import { readStamp } from "@/lib/read-turn";
import { readingOf } from "@/lib/reading-line";
import { NONE_RATED } from "@/lib/reliability-ui";
import { shelfDays } from "@/lib/shelf-days";
import { shelfGroups } from "@/lib/shelf-bay";
import { shelfNote } from "@/lib/shelf-notes";
import { noneRated } from "@/lib/shelf-now";
import { unitPicture } from "@/lib/unit-picture";
import { useNow } from "@/lib/use-now";
import { useRead } from "@/lib/use-read";
import { CHANGES_LIMIT, useShelf, useShelfChanges, useShelfRows } from "@/lib/use-shelf";
import { ProductWindow } from "@/components/category/ProductWindow";
import { useFadeOnChange } from "@/components/common/news";
import { ReadingLine } from "@/components/common/ReadingLine";
import { ShelfHeading } from "@/components/common/ShelfHeading";
import { DAY_COLUMNS, ShelfList, ShelfLoading, shelfScale } from "@/components/common/ShelfList";
import { useShelfPhoto } from "@/components/common/ShelfPhoto";
import { Button } from "@/components/ui/Button";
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
  const days = chosenDays ?? openingDays(readAt, now);
  const pictures = useMemo(() => new Map(data?.items.map((p) => [p.sku_id, unitPicture(p)])), [data]);
  const categories = useMemo(() => categoryOptionsFrom(data?.items.map((p) => p.category) ?? []).slice(1), [data]);

  // Everything but the shelf is read again when the shelf has a reading newer than the one the page opened with; the
  // shelf's first answer does not move the stamp, so opening the page reads each thing once.
  const [firstReading, setFirstReading] = useState<string | null>(null);
  if (reading && firstReading === null) setFirstReading(reading.at ?? "");
  const stamp = readStamp(readAt && firstReading !== null && readAt !== firstReading ? readAt : "", now);

  // which period to open with is known once the time of the last reading is
  const kpi = useRead(isApproved && (data || shelf.failed) ? `${days}|${category}` : null, stamp, () => api.getKpi({ days, category: category || undefined }));
  // of every category, whatever the period below is set to: it also says on which days the shelf was measured
  const shares = useRead(isApproved ? "shares" : null, stamp, () => api.getTrends("osa", { days: DEFAULT_DAYS }));
  const alerts = useAlertWalk({ api, approved: isApproved, team, now, stamp, onAnswered: kpi.reload });

  const newest = changes.data;
  /** Whether anybody measured the shelf on one of the last 14 days; undefined when that is not known. */
  const measuredOn = useCallback(
    (day: string) => {
      const point = shares.data?.points.find((p) => p.t === day);
      return point && point.value !== null;
    },
    [shares.data]
  );
  const columns = useMemo(
    () => shelfDays(readAt, now, measuredOn, readBackTo(newest?.items ?? [], Boolean(newest?.next_cursor), DEFAULT_DAYS)),
    [readAt, now, measuredOn, newest]
  );
  // a day without a change is not called quiet before it is known that it was measured
  const known = newest && (shares.data || shares.failed) ? newest.items : changes.failed && !newest ? null : undefined;
  const openDay = (day: string) => setListed({ day, days: DEFAULT_DAYS, category: "" });

  const { groups, hidden, long } = shelfGroups(plan ?? [], allRows);
  const unrated = noneRated(plan ?? []);
  const line = useFadeOnChange<HTMLDivElement>(readAt);

  return (
    <Page
      title="Dashboard"
      // a list that could not be read has no time to say; the shelf says it failed
      line={
        failed && !alerts.link ? undefined : (
          <div className="flex flex-wrap items-center justify-between gap-x-4">
            <div ref={line}>{!failed && <ReadingLine reading={reading} />}</div>
            {alerts.link}
          </div>
        )
      }
      action={photo.button}
    >
      {photo.rest}
      {alerts.problem}
      <section id={SHELF_ID} tabIndex={-1} data-shelf-card="all" data-shelf-events className={`outline-none ${shelfScale(plan)}`}>
        <div className={`grid grid-cols-[minmax(0,1fr)] gap-x-3 ${columns.length > 0 ? DAY_COLUMNS : ""}`}>
          <div className="min-w-0 @[860px]:col-span-3">
            <ShelfHeading plan={plan} readAt={readAt} old={old} now={now} failed={failed} sums />
          </div>
          <DayHeadings days={columns} onOpen={openDay} />
        </div>

        {plan === null ? (
          failed ? (
            <LoadFailed what="The shelf" onRetry={() => void shelf.reload()} busy={shelf.busy} className="mt-3" />
          ) : (
            <ShelfLoading />
          )
        ) : plan.length === 0 ? (
          <p data-shelf-message className="border-b-[1.5px] border-[var(--steel)] py-6 text-body text-[var(--text-muted)]">
            No shelf plan yet. An administrator sets it in Settings.
          </p>
        ) : (
          <div className="mt-1.5">
            {changes.failed && !newest && <LoadFailed what="The changes" onRetry={() => void changes.reload()} busy={changes.busy} className="mb-2 mt-3" />}
            <ShelfList
              plan={plan}
              groups={groups}
              readAt={readAt}
              old={old}
              note={(row) => shelfNote(row, newest?.items ?? [], readAt, now)}
              rated={!unrated}
              days={columns.length > 0 ? (row) => <DayCells row={row} days={columns} changes={known} /> : undefined}
            />
            {(long || unrated) && (
              <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 pt-3">
                {long && (
                  <Button kind="words" onClick={() => setAllRows(!allRows)}>
                    {allRows ? "Show fewer products" : `Show ${hidden} ${groups.some((g) => g.heading) ? "more " : ""}in stock`}
                  </Button>
                )}
                {unrated && (
                  <p data-none-rated className="text-note text-[var(--text-muted)]">
                    {NONE_RATED}
                  </p>
                )}
              </div>
            )}
            {columns.length > 0 && <DayButtons days={columns} onOpen={openDay} />}
          </div>
        )}
      </section>

      <div>
        <WholePeriod
          api={api}
          days={days}
          onDays={setDays}
          category={category}
          onCategory={setCategory}
          categories={categories}
          kpi={kpi}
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
      </div>

      {listed && (
        <AllChanges
          at={listed.day}
          measured={measuredOn}
          first={listed.days === DEFAULT_DAYS && !listed.category ? (newest ?? undefined) : undefined}
          pictures={pictures}
          load={(kind, cursor) => api.getShelfEvents({ days: listed.days, category: listed.category || undefined, kind, limit: CHANGES_LIMIT, cursor })}
          now={now}
          accuracy={accuracyText(kpi.data?.alert_accuracy)}
          empty={noChangeText(kpi.data ?? null, listed.days, readAt, now)}
          onPhotos={alerts.openOne}
          onClose={() => setListed(null)}
        />
      )}
      {alerts.rest}
      <ProductWindow />
    </Page>
  );
}
