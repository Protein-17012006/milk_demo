"use client";

// Home, the first page after signing in: for the team what waits for them, then what the shelf is short of. Nothing else:
// the whole shelf is on the Dashboard.

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { createApiClient } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { SHELF_ID } from "@/lib/links";
import { readingOf } from "@/lib/reading-line";
import { homeShelf } from "@/lib/home-shelf";
import { shelfNote } from "@/lib/shelf-notes";
import { ALERTS_QUERY, alertsToConfirm, readingsToCheck, waitingRows, type AlertCount } from "@/lib/team-work";
import { useNow } from "@/lib/use-now";
import { useShelf, useShelfChanges, useShelfRows } from "@/lib/use-shelf";
import { ProductWindow } from "@/components/category/ProductWindow";
import { ReadingLine } from "@/components/common/ReadingLine";
import { ShelfHeading, SkipToShelf } from "@/components/common/ShelfHeading";
import { ShelfList, ShelfLoading, shelfScale } from "@/components/common/ShelfList";
import { useShelfPhoto } from "@/components/common/ShelfPhoto";
import { FOCUS, LinkButton } from "@/components/ui/Button";
import { LoadFailed } from "@/components/ui/Notice";
import { Page } from "@/components/ui/Page";

type Waiting = { readings: number | null; frames: number | null; alerts: AlertCount | null };
const NOT_READ: Waiting = { readings: null, frames: null, alerts: null };

/**
 * The team's three counts, read once, one after the other and after the shelf (the account runs few Lambdas at once).
 * A count whose read failed stays null, and its row still opens the page that does the work.
 */
function useWaiting(wanted: boolean): Waiting {
  const { getIdToken } = useAuth();
  const [waiting, setWaiting] = useState<Waiting>(NOT_READ);
  const asked = useRef(false);

  useEffect(() => {
    if (!wanted || asked.current) return;
    asked.current = true;
    const api = createApiClient(getIdToken);
    const read = async <K extends keyof Waiting>(key: K, count: () => Promise<Waiting[K]>) => {
      try {
        const value = await count();
        setWaiting((w) => ({ ...w, [key]: value }));
      } catch {
        // Stays a dash: 0 would say there is nothing to do.
      }
    };
    void (async () => {
      await read("readings", async () => readingsToCheck((await api.getReviewQueue()).items).length);
      await read("frames", async () => (await api.listAudits("pending", 0)).counts.pending);
      await read("alerts", async () => {
        const { items, next_cursor } = await api.getShelfEvents(ALERTS_QUERY);
        return { n: alertsToConfirm(items).length, more: next_cursor !== null };
      });
    })();
  }, [wanted, getIdToken]);

  return waiting;
}

/** Each line opens the work itself, not a page on which it has to be found. */
function WaitingWork({ waiting }: { waiting: Waiting }) {
  const rows = waitingRows(waiting);
  return (
    <section data-waiting-work>
      <h2 className="text-number font-semibold tracking-[-0.01em] text-[var(--text-primary)]">Waiting for the team</h2>
      {rows.length === 0 ? (
        <p className="mt-1 text-body text-[var(--text-secondary)]">Nothing is waiting for the team.</p>
      ) : (
        <ul className="mt-1.5 border-t-[1.5px] border-[var(--steel)]">
          {rows.map((row) => (
            <li key={row.key} className="border-b-[1.5px] border-[var(--steel)]">
              <Link
                href={row.href}
                prefetch={false}
                data-waiting={row.key}
                className={`group flex min-h-11 items-center gap-3 py-1.5 text-title text-[var(--text-secondary)] hover:text-[var(--text-primary)] ${FOCUS}`}
              >
                <span className="min-w-11 text-right font-semibold text-[var(--text-primary)]">{row.n}</span>
                <span className="min-w-0">{row.text}</span>
                <ChevronRight aria-hidden="true" className="h-4 w-4 shrink-0 text-[var(--text-muted)] group-hover:text-[var(--text-primary)]" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function HomeView() {
  const { hasGroup } = useAuth();
  const team = hasGroup("team_admin", "field_team");
  const { data, failed, busy, reload } = useShelf();
  const changes = useShelfChanges();
  const { rows: plan } = useShelfRows();
  const now = useNow();
  const photo = useShelfPhoto(now);
  const waiting = useWaiting(team && (data !== null || failed));

  const reading = data ? readingOf(data.displays, now, { asOf: data.as_of }) : null;
  const readAt = reading?.at ?? null;
  const old = reading?.old ?? false;
  const items = changes.data?.items ?? [];
  // the page's clock ticks twice a minute: a reading can be ahead of it
  const moment = readAt && Date.parse(readAt) > now.getTime() ? new Date(readAt) : now;
  const shelf = homeShelf(plan ?? [], items, moment, old);

  return (
    <Page title="Home" line={!data && failed ? null : <ReadingLine reading={reading} />} action={photo.button}>
      <SkipToShelf />
      {photo.rest}
      {team && <WaitingWork waiting={waiting} />}
      <section id={SHELF_ID} tabIndex={-1} data-shelf-card="look" className={`outline-none ${shelfScale(plan, shelf.rows)}`}>
        <ShelfHeading plan={plan} readAt={readAt} old={old} now={now} failed={failed && !data} />
        {plan === null ? (
          failed ? (
            <LoadFailed what="The shelf" onRetry={() => void reload()} busy={busy} className="mt-3" />
          ) : (
            <ShelfLoading rows={2} />
          )
        ) : plan.length === 0 ? (
          <p data-shelf-message className="border-b-[1.5px] border-[var(--steel)] py-6 text-body text-[var(--text-muted)]">
            No shelf plan yet. An administrator sets it in Settings.
          </p>
        ) : (
          <>
            {shelf.quiet && (
              <p data-all-in-stock className="mt-1 text-title text-[var(--text-primary)]">
                {shelf.quiet}
              </p>
            )}
            <div className="mt-1.5">
              <ShelfList plan={plan} groups={[{ rows: shelf.rows }]} readAt={readAt} old={old} note={(row) => shelf.back.get(row.skuId) ?? shelfNote(row, items, readAt, now)} />
            </div>
            <LinkButton kind="words" href="/dashboard/" data-rest className="mt-3 inline-flex items-center gap-1">
              {shelf.rest ?? "Open the Dashboard"}
              <ChevronRight aria-hidden="true" className="h-4 w-4" />
            </LinkButton>
          </>
        )}
      </section>
      <ProductWindow />
    </Page>
  );
}
