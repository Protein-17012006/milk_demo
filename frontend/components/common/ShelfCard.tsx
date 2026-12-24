"use client";

// The shelf of one store at the last reading: a summary line, then its products, worst first. The Dashboard shows
// every product, Home only those that need a look; both are this card, so they cannot say different numbers.

import React, { useState } from "react";
import Link from "next/link";
import { shelfHeading } from "@/lib/reading-line";
import { NONE_RATED } from "@/lib/reliability-ui";
import { firstRows, needsLook, noneRated, shelfNowSummary, summaryParts, type ShelfNowRow } from "@/lib/shelf-now";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { ProductRow, ProductRowsLoading } from "./ProductRow";

const HOME_ROWS = 5;
const DASHBOARD_ROWS = 12;

interface ShelfCardProps {
  /** The plan's products (shelfNowRows); null until the first answer. */
  rows: ShelfNowRow[] | null;
  /** all: every product. look: only what is out of stock, low or not in view. */
  show: "all" | "look";
  old: boolean;
  now: Date;
  /** The product list could not be read and there is none to show. */
  failed: boolean;
  onRetry: () => void;
  /** The new read is on its way. */
  busy?: boolean;
  /** At the right of the heading: the shelf photo, or the way to the Dashboard. */
  action?: React.ReactNode;
}

export function ShelfCard({ rows, show, old, now, failed, onRetry, busy, action }: ShelfCardProps) {
  const [open, setOpen] = useState(false);
  const planned = rows ?? [];
  const wanted = show === "look" ? needsLook(planned) : planned;
  const shown = show === "look" ? wanted.slice(0, HOME_ROWS) : open ? wanted : firstRows(wanted, DASHBOARD_ROWS);
  const unrated = noneRated(planned);

  const note = rows === null ? (failed ? null : <Skeleton className="mt-1 h-[13px] w-[240px]" />) : planned.length > 0 && (
    <span data-shelf-summary>
      {summaryParts(shelfNowSummary(planned)).map((part, i) => (
        <React.Fragment key={part.key}>
          {i > 0 && " · "}
          <span data-kpi={part.key} data-kpi-value={part.n}>
            {part.text}
          </span>
        </React.Fragment>
      ))}
    </span>
  );

  return (
    <Card data-shelf-card={show} title={rows === null ? "The shelf" : shelfHeading(old)} note={note} action={action} flush={rows === null || planned.length === 0 || wanted.length > 0}>
      {rows === null ? (
        failed ? (
          <div className="p-5">
            <LoadFailed what="The shelf" onRetry={onRetry} busy={busy} />
          </div>
        ) : (
          <ProductRowsLoading rows={show === "look" ? 2 : 5} />
        )
      ) : planned.length === 0 ? (
        <p data-shelf-message className="px-5 py-6 text-body text-[var(--text-muted)]">
          No shelf plan yet. An administrator sets it in Settings.
        </p>
      ) : (
        wanted.length > 0 && (
          <>
            {unrated && (
              <p data-none-rated className="border-b border-[var(--border-subtle)] px-5 py-2 text-note text-[var(--text-muted)]">
                {NONE_RATED}
              </p>
            )}
            <ul className="divide-y divide-[var(--border-subtle)]">
              {shown.map((r) => (
                <ProductRow
                  key={r.skuId}
                  name={r.name}
                  imageUrl={r.imageUrl}
                  packType={r.packType}
                  units={r.units}
                  status={r.status}
                  badge={unrated ? null : r.badge}
                  notInView={r.notInView}
                  old={old}
                  now={now}
                />
              ))}
            </ul>
            {shown.length < wanted.length &&
              (show === "look" ? (
                <Link
                  href="/dashboard/"
                  className="flex min-h-11 items-center border-t border-[var(--border-subtle)] px-5 text-body text-[var(--text-secondary)] transition-colors hover:bg-[var(--surface-subtle)] hover:text-[var(--text-primary)]"
                >
                  and {wanted.length - shown.length} more
                </Link>
              ) : (
                <div className="border-t border-[var(--border-subtle)] px-5 py-1.5">
                  <Button kind="quiet" size={32} onClick={() => setOpen(true)} className="-ml-3">
                    Show all {wanted.length} products
                  </Button>
                </div>
              ))}
          </>
        )
      )}
    </Card>
  );
}
