"use client";

// Home, the first page after signing in: for the team what waits for them, then what the shelf is short of. Nothing else:
// the whole shelf is on the Dashboard.

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { alertDays, alertGoal, alertsQuery } from "@/lib/alert-goal";
import { withAnswers } from "@/lib/alert-walk";
import { createApiClient, type ApiShelfEvent } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { leaveHome, takeLine } from "@/lib/home-work";
import { SHELF_ID } from "@/lib/links";
import { readingOf, shelfHeading } from "@/lib/reading-line";
import { homeShelf } from "@/lib/home-shelf";
import { shelfNote } from "@/lib/shelf-notes";
import { waitingRows } from "@/lib/team-work";
import { useJustShown } from "@/lib/use-just-shown";
import { useNow } from "@/lib/use-now";
import { useAnswers, useShelf, useShelfChanges, useShelfRows } from "@/lib/use-shelf";
import { ProductWindow } from "@/components/category/ProductWindow";
import { ProductRowsLoading } from "@/components/common/ProductRow";
import { ReadingLine } from "@/components/common/ReadingLine";
import { ShelfList } from "@/components/common/ShelfList";
import { useShelfPhoto } from "@/components/common/ShelfPhoto";
import { ShelfSummary } from "@/components/common/ShelfSummary";
import { FOCUS_INSIDE } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { LoadFailed } from "@/components/ui/Notice";
import { Page } from "@/components/ui/Page";

type Read = { frames: number | null; alerts: { items: ApiShelfEvent[]; more: boolean } | null };
const NOT_READ: Read = { frames: null, alerts: null };
type Counts = { waiting: Parameters<typeof waitingRows>[0]; failed: boolean; again: () => void };

/**
 * The team's two counts, one after the other and after the shelf (the account runs few Lambdas at once), and again with
 * every new reading of the shelf. What is answered about an alert on this site counts at once. A count whose read failed
 * stays as it was, and its row still opens the page that does the work. readAt: null while it is not known, and then nothing
 * is read yet. days: how far back the alerts go (alertDays); null when the camera's last reading is not known, and then the
 * alerts are not counted: the wrong window could say that none waits.
 */
function useWaiting(wanted: boolean, readAt: string | null, days: number | null): Counts {
  const { getIdToken } = useAuth();
  const { given } = useAnswers();
  const [held, setHeld] = useState<Read>(NOT_READ);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!wanted || readAt === null) return;
    let here = true;
    const api = createApiClient(getIdToken);
    let bad = false;
    const read = async <K extends keyof Read>(key: K, count: () => Promise<Read[K]>) => {
      if (!here) return; // on another page: nobody waits for the rest
      try {
        const value = await count();
        if (here) setHeld((w) => ({ ...w, [key]: value }));
      } catch {
        bad = true;
        if (here) setFailed(true); // it stays a dash: 0 would say there is nothing to do
      }
    };
    void (async () => {
      await read("frames", async () => (await api.listAudits("pending", 0)).counts.pending);
      if (days !== null) {
        await read("alerts", async () => {
          const { items, next_cursor } = await api.getShelfEvents(alertsQuery(days));
          return { items, more: next_cursor !== null };
        });
      }
      if (here && !bad) setFailed(false);
    })();
    return () => {
      here = false;
    };
  }, [wanted, readAt, days, attempt, getIdToken]);

  const again = () => setAttempt((n) => n + 1);
  const alerts = held.alerts && alertGoal(withAnswers(held.alerts.items, given), held.alerts.more);
  return { waiting: { frames: held.frames, alerts }, failed, again };
}

/** Each line opens the work itself, not a page on which it has to be found. */
function WaitingWork({ waiting, failed, again, onClickCapture }: Counts & Pick<React.ComponentProps<"section">, "onClickCapture">) {
  const rows = waitingRows(waiting);
  // back from the work of a line: the keyboard goes on from there
  useEffect(() => {
    const line = takeLine();
    if (line) document.querySelector<HTMLElement>(`[data-waiting="${line}"]`)?.focus({ preventScroll: true });
  }, []);
  return (
    <Card data-waiting-work title="Waiting for the team" flush className="overflow-hidden" onClickCapture={onClickCapture}>
      {rows.length === 0 ? (
        <p className="px-5 py-4 text-body text-[var(--text-muted)]">Nothing is waiting for the team.</p>
      ) : (
        <ul className="divide-y divide-[var(--border-subtle)]">
          {rows.map((row, i) => (
            <li key={row.key}>
              <Link
                href={row.href}
                prefetch={false}
                data-waiting={row.key}
                onClick={(e) => !e.ctrlKey && !e.metaKey && !e.shiftKey && leaveHome(row.key)}
                className={`${ROW} ${i === rows.length - 1 && !failed ? LAST : ""}`}
              >
                <span className="min-w-9 shrink-0 text-right text-title font-semibold tabular-nums text-[var(--text-primary)]">{row.n}</span>
                <span className="min-w-0 flex-1 sm:flex sm:flex-wrap sm:items-baseline sm:gap-x-2">
                  <span className="block">{row.text}</span>
                  <span aria-hidden="true" className="text-note text-[var(--text-muted)] max-sm:hidden">
                    ·
                  </span>
                  <span className="block text-note text-[var(--text-muted)]">{row.why}</span>
                </span>
                <ChevronRight aria-hidden="true" className="h-4 w-4 shrink-0 text-[var(--text-muted)]" />
              </Link>
            </li>
          ))}
        </ul>
      )}
      {failed && (
        <div className="border-t border-[var(--border-subtle)] p-3">
          <LoadFailed what="A count" onRetry={again} />
        </div>
      )}
    </Card>
  );
}

const ROW = `flex min-h-11 items-center gap-3 px-5 py-2 text-body text-[var(--text-secondary)] transition-colors hover:bg-[var(--surface-subtle)] hover:text-[var(--text-primary)] ${FOCUS_INSIDE}`;

/** The outline of a row at the foot of its card follows the card's round corners. */
const LAST = "rounded-b-[15px]";

export function HomeView() {
  const { hasGroup } = useAuth();
  const team = hasGroup("team_admin", "field_team");
  const { data, failed, busy, reload } = useShelf();
  const changes = useShelfChanges();
  const { rows: plan } = useShelfRows();
  const now = useNow();
  const photo = useShelfPhoto(now);

  const reading = data ? readingOf(data.displays, now, { asOf: data.as_of }) : null;
  const readAt = reading?.at ?? null;
  const old = reading?.old ?? false;
  const counts = useWaiting(team, data ? (readAt ?? "") : failed ? "" : null, data ? alertDays(readAt, now) : null);
  const items = changes.data?.items ?? [];
  // the page's clock ticks twice a minute: a reading can be ahead of it
  const moment = readAt && Date.parse(readAt) > now.getTime() ? new Date(readAt) : now;
  const shelf = homeShelf(plan ?? [], items, moment, old);

  // one press asks for everything that failed, whichever part it stands beside
  const retry = () => {
    if (failed) void reload();
    if (changes.failed) void changes.reload();
    if (counts.failed) counts.again();
  };
  const justShown = useJustShown();
  // the second half of a double click on the cross of a window: it was not meant for the line under it
  const stray = (e: React.MouseEvent) => {
    if (e.detail === 0 || !justShown()) return;
    e.preventDefault();
    e.stopPropagation();
  };
  const listed = plan !== null && shelf.rows.length > 0;

  return (
    <Page title="Home" line={!data && failed ? null : <ReadingLine reading={reading} />}>
      {photo.rest}
      {team && <WaitingWork {...counts} again={retry} onClickCapture={stray} />}
      <Card
        id={SHELF_ID}
        tabIndex={-1}
        data-shelf-card="look"
        title={plan === null ? "The shelf" : shelfHeading(old)}
        // a long list says first how long it is
        note={plan !== null && shelf.rows.length > 5 ? <ShelfSummary plan={plan} readAt={readAt} /> : null}
        action={photo.button}
        flush
        className="overflow-hidden outline-none"
        onClickCapture={stray}
      >
        {plan === null ? (
          failed ? (
            <div className="p-5">
              <LoadFailed what="The shelf" onRetry={retry} busy={busy} />
            </div>
          ) : (
            <ProductRowsLoading rows={2} />
          )
        ) : plan.length === 0 ? (
          <p data-shelf-message className="px-5 py-6 text-body text-[var(--text-muted)]">
            No shelf plan yet. An administrator sets it in Settings.
          </p>
        ) : (
          <>
            {/* without the changes a product to check cannot be told from one that ran out */}
            {changes.failed && !changes.data && (
              <div className="border-b border-[var(--border-subtle)] p-3">
                <LoadFailed what="What changed" onRetry={retry} busy={changes.busy} />
              </div>
            )}
            {shelf.quiet && (
              <p data-all-in-stock className="px-5 py-4 text-body text-[var(--text-primary)]">
                {shelf.quiet}
              </p>
            )}
            {listed && <ShelfList plan={plan} rows={shelf.rows} readAt={readAt} old={old} note={(row) => shelf.back.get(row.skuId) ?? shelfNote(row, items, readAt, now)} />}
            <Link href="/dashboard/" data-rest className={`border-t border-[var(--border-subtle)] ${ROW} ${LAST}`}>
              <span className="min-w-0 flex-1">{shelf.rest ?? "Open the Dashboard"}</span>
              <ChevronRight aria-hidden="true" className="h-4 w-4 shrink-0 text-[var(--text-muted)]" />
            </Link>
          </>
        )}
      </Card>
      <ProductWindow onAnswered={counts.again} />
    </Page>
  );
}
