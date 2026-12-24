"use client";

// Home: what the shelf is short of, and for the team what waits for them.

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { createApiClient } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { readingOf } from "@/lib/reading-line";
import { shelfNowRows } from "@/lib/shelf-now";
import { ALERTS_QUERY, alertsToConfirm, readingsToCheck, waitingRows, type AlertCount } from "@/lib/team-work";
import { useNow } from "@/lib/use-now";
import { useShelf } from "@/lib/use-shelf";
import { ProductWindow } from "@/components/category/ProductWindow";
import { ReadingLine } from "@/components/common/ReadingLine";
import { ShelfCard } from "@/components/common/ShelfCard";
import { FOCUS_INSIDE, LinkButton } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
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

function WaitingCard({ waiting }: { waiting: Waiting }) {
  const rows = waitingRows(waiting);
  return (
    <Card title="Waiting for the team" flush>
      {rows.length === 0 ? (
        <p className="px-5 py-4 text-body text-[var(--text-muted)]">Nothing is waiting for the team.</p>
      ) : (
        <ul className="divide-y divide-[var(--border-subtle)]">
          {rows.map((row) => (
            <li key={row.key}>
              <Link
                href={row.href}
                prefetch={false}
                data-waiting={row.key}
                className={`flex min-h-11 items-center gap-3 px-5 py-2 text-body transition-colors hover:bg-[var(--surface-subtle)] ${FOCUS_INSIDE}`}
              >
                <span className="w-12 shrink-0 text-right text-title font-semibold tabular-nums">{row.n}</span>
                <span className="min-w-0 flex-1 text-[var(--text-secondary)]">{row.text}</span>
                <ChevronRight className="h-4 w-4 shrink-0 text-[var(--text-muted)]" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function HomeView() {
  const { hasGroup } = useAuth();
  const team = hasGroup("team_admin", "field_team");
  const { data, failed, busy, reload } = useShelf();
  const now = useNow();
  const waiting = useWaiting(team && (data !== null || failed));

  const reading = data ? readingOf(data.displays, now, { asOf: data.as_of }) : null;
  const old = reading?.old ?? false;

  return (
    <Page title="Home" line={!data && failed ? null : <ReadingLine reading={reading} />}>
      <ShelfCard
        show="look"
        rows={data ? shelfNowRows(data.items) : null}
        old={old}
        now={now}
        failed={failed}
        onRetry={() => void reload()}
        busy={busy}
        action={
          <LinkButton href="/dashboard/" kind="quiet" size={32} aria-label="Open the Dashboard" className="-mr-3">
            {/* short enough on a phone to stand beside the heading */}
            <span>
              <span className="max-sm:hidden">Open the </span>Dashboard
            </span>
            <ChevronRight className="h-4 w-4" strokeWidth={1.9} />
          </LinkButton>
        }
      />
      {team && <WaitingCard waiting={waiting} />}
      <ProductWindow />
    </Page>
  );
}
