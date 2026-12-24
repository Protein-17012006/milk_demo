"use client";

// What changed for one product, in its card: a line for each day, newest first, and under the newest one every change with
// its photos. It uses the changes all pages share, so opening a card reads nothing; when they are missing only this part
// says so.

import React, { useMemo, useState } from "react";
import { ChevronDown } from "lucide-react";
import { createApiClient, type ApiShelfEvent, type ShelfVerdict } from "@/lib/api";
import { changeId } from "@/lib/alert-walk";
import { useAuth } from "@/lib/auth";
import { gapTexts, kindsText } from "@/lib/change-words";
import type { SeenAgain } from "@/lib/check-shelf";
import { DEFAULT_DAYS } from "@/lib/over-time";
import { dayHeading, dayOf, wholeDay } from "@/lib/photo-days";
import { bucketIso, timeText } from "@/lib/time";
import { useAnswers, useShelfChanges } from "@/lib/use-shelf";
import { ChangesLoading } from "@/components/reports/AllChanges";
import { ChangePhotos } from "@/components/reports/ChangePhotos";
import { ChangeLines } from "@/components/reports/ChangeRow";
import { Button, FOCUS_INSIDE } from "@/components/ui/Button";
import { LoadFailed } from "@/components/ui/Notice";

/** Days on show before the button; two more than this are shown too. */
const DAYS_SHOWN = 6;

interface CardChangesProps {
  sku: string;
  /** What the camera saw of it after it had been counted out. */
  again: SeenAgain | null;
  team: boolean;
  now: Date;
}

export function CardChanges({ sku, again, team, now }: CardChangesProps) {
  const { getIdToken } = useAuth();
  const api = useMemo(() => createApiClient(getIdToken), [getIdToken]);
  const { data, failed, busy, reload } = useShelfChanges();
  const [open, setOpen] = useState<ApiShelfEvent | null>(null);
  const [every, setEvery] = useState(false);
  const { given, keep } = useAnswers();

  const all = data?.items ?? [];
  const more = Boolean(data?.next_cursor); // the shared read stops at 200 changes
  const days = new Map<string, ApiShelfEvent[]>();
  for (const e of all) if (e.sku_id === sku) days.set(dayOf(e), [...(days.get(dayOf(e)) ?? []), e]);
  const shown = every || days.size <= DAYS_SHOWN + 2 ? [...days] : [...days].slice(0, DAYS_SHOWN);
  const oldest = more && all.length > 0 ? timeText(bucketIso(all[all.length - 1].at), now) : null;

  const answer = async (verdict: ShelfVerdict) => {
    if (!open) return;
    await api.saveShelfEventVerdict(open.store_id, open.event_key, verdict);
    keep(open, verdict);
  };

  return (
    <section data-card-changes className="min-w-0">
      <h3 className="border-b border-[var(--border-subtle)] pb-1.5 text-body font-medium">What changed</h3>
      {!data ? (
        failed ? (
          <LoadFailed what="The changes" onRetry={() => void reload()} busy={busy} className="mt-3" />
        ) : (
          <ChangesLoading rows={3} />
        )
      ) : (
        <>
          {shown.map(([day, items], i) => (
            <details key={day} open={i === 0} data-card-day={day} className="group border-b border-[var(--border-subtle)]">
              <summary className={`flex min-h-10 cursor-pointer list-none items-center gap-x-3 py-1.5 text-body hover:bg-[var(--surface-subtle)] [&::-webkit-details-marker]:hidden ${FOCUS_INSIDE}`}>
                <span className="shrink-0 font-medium">{dayHeading(day, now)}</span>
                <span className="ml-auto text-right text-[var(--text-secondary)]">{kindsText(items, !wholeDay(day, all, more), again)}</span>
                <ChevronDown aria-hidden="true" className="h-4 w-4 shrink-0 text-[var(--text-secondary)] transition-transform group-open:rotate-180" />
              </summary>
              <div className="pb-2">
                {gapTexts(items).map((gap) => (
                  <p key={gap} data-shelf-event-gap className="pb-1 text-note text-[var(--text-secondary)]">
                    {gap}
                  </p>
                ))}
                <ChangeLines items={items} again={again} onPhotos={setOpen} />
              </div>
            </details>
          ))}
          {shown.length < days.size && (
            <Button kind="words" data-card-days onClick={() => setEvery(true)} className="mt-2">
              Show {days.size - shown.length} earlier days
            </Button>
          )}
          <p className="pt-2 text-note text-[var(--text-muted)]">
            {days.size === 0
              ? `No change was read ${oldest ? `since ${oldest}` : `in the last ${DEFAULT_DAYS} days`}.`
              : oldest
                ? `The list goes back to ${oldest}.`
                : `The list goes back ${DEFAULT_DAYS} days.`}
          </p>
        </>
      )}
      {open && (
        <ChangePhotos
          event={open}
          place={null}
          older={null}
          onRetryOlder={() => {}}
          now={now}
          team={team}
          verdict={given[changeId(open)] ?? open.verdict}
          answered={undefined}
          loadPhotos={api.getShelfEventPhotos}
          onAnswer={answer}
          onClose={() => setOpen(null)}
        />
      )}
    </section>
  );
}
