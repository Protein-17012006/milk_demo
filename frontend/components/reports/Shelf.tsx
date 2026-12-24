"use client";

// The shelf at the last reading, drawn: one bay for every product of the plan, worst first. The number stands between
// the goods and the name, so the three are read in one look. A row leads to the product's card on Category.

import React, { useEffect, useRef } from "react";
import Link from "next/link";
import { productHref } from "@/lib/links";
import { shelfHeading } from "@/lib/reading-line";
import { NONE_RATED, reliabilityLine } from "@/lib/reliability-ui";
import { countsTwoKinds, TWO_KINDS } from "@/lib/shelf-bay";
import { firstRows, noneRated, notInViewText, shelfNowSummary, summaryParts, type ShelfNowRow } from "@/lib/shelf-now";
import { unitPicture } from "@/lib/unit-picture";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { Bay, Count, StateWord, WORDS } from "./ShelfParts";
import { FRAME, type Pointed, pointing } from "./pointing";

/** The rows before "Show all". */
export const FIRST_ROWS = 12;

interface ShelfProps {
  /** The plan's products (shelfNowRows); null until the first answer. */
  rows: ShelfNowRow[] | null;
  old: boolean;
  now: Date;
  /** The product list could not be read and there is none to show. */
  failed: boolean;
  busy: boolean;
  onRetry: () => void;
  /** At the right of the heading: the shelf photo. */
  action?: React.ReactNode;
  /** Every product is on show, not only the first ones. */
  all: boolean;
  onAll: () => void;
  /** The product pointed at, here or in What changed. */
  pointed: Pointed | null;
  onPoint: (to: Pointed | null) => void;
  /** The product of the change that was pressed: its row comes into sight. */
  called: string | null;
}

export function Shelf({ rows, old, now, failed, busy, onRetry, action, all, onAll, pointed, onPoint, called }: ShelfProps) {
  const planned = rows ?? [];
  const shown = all ? planned : firstRows(planned, FIRST_ROWS);
  const unrated = noneRated(planned);

  const list = useRef<HTMLUListElement>(null);
  useEffect(() => {
    // beside the changes only: where the two stand under each other, the change opens the bay in its own place
    if (!called || !window.matchMedia("(min-width: 1280px)").matches) return;
    [...(list.current?.children ?? [])].find((li) => (li as HTMLElement).dataset.sku === called)?.scrollIntoView({ block: "nearest" });
  }, [called]);

  return (
    <section data-shelf-card="all" className="min-w-0">
      <div className="grid min-h-12 grid-cols-[minmax(0,1fr)_auto] items-start gap-x-4">
        <div className="contents md:block">
          <h2 className="text-number font-semibold tracking-[-0.01em] text-[var(--text-primary)]">{rows === null ? "The shelf" : shelfHeading(old)}</h2>
          {rows === null
            ? !failed && <Skeleton className="mt-1.5 h-[13px] w-[240px] max-md:row-start-2" />
            : planned.length > 0 && (
                <p data-shelf-summary className="mt-0.5 text-body text-[var(--text-secondary)] max-md:col-span-2 max-md:row-start-2">
                  {summaryParts(shelfNowSummary(planned)).map((part, i) => (
                    <React.Fragment key={part.key}>
                      {i > 0 && " · "}
                      <span data-kpi={part.key} data-kpi-value={part.n} className={part.key === "out" || part.key === "low" ? "font-semibold text-[var(--text-primary)]" : ""}>
                        {part.text}
                      </span>
                    </React.Fragment>
                  ))}
                </p>
              )}
        </div>
        {action}
      </div>

      {rows === null ? (
        failed ? (
          <LoadFailed what="The shelf" onRetry={onRetry} busy={busy} className="mt-3 rounded-none!" />
        ) : (
          <ShelfLoading />
        )
      ) : planned.length === 0 ? (
        <p data-shelf-message className="border-b-[1.5px] border-[var(--steel)] py-6 text-body text-[var(--text-muted)]">
          No shelf plan yet. An administrator sets it in Settings.
        </p>
      ) : (
        <>
          <ul ref={list} className="mt-2 md:mt-3">
            {shown.map((r) => (
              <ShelfRow key={r.skuId} row={r} old={old} now={now} badge={!unrated} on={pointed?.sku === r.skuId} onPoint={onPoint} />
            ))}
          </ul>
          <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 pt-2.5">
            {shown.length < planned.length && (
              <button type="button" onClick={onAll} className={WORDS}>
                Show all {planned.length} products
              </button>
            )}
            {unrated && (
              <p data-none-rated className="text-note text-[var(--text-muted)]">
                {NONE_RATED}
              </p>
            )}
          </div>
        </>
      )}
    </section>
  );
}

function ShelfRow({ row, old, now, badge, on, onPoint }: { row: ShelfNowRow; old: boolean; now: Date; badge: boolean; on: boolean; onPoint: (to: Pointed | null) => void }) {
  return (
    <li
      data-sku-row={row.name}
      data-sku={row.skuId}
      data-status={row.status}
      data-on={on || undefined}
      className={`relative border-b-[1.5px] border-[var(--steel)] ${FRAME}`}
      {...pointing({ sku: row.skuId }, onPoint)}
    >
      <Link
        href={productHref(row.name)}
        prefetch={false}
        scroll={false}
        // a phone: the name has the whole first line, under it the goods at the left, the number and the state at the right
        className={`grid ${COLUMNS} outline-none md:grid-cols-[var(--bay)_46px_minmax(0,1fr)] md:grid-rows-[minmax(8px,1fr)_auto_auto_auto_minmax(8px,1fr)] md:gap-x-3.5`}
      >
        <span className="col-span-3 row-start-1 pt-2.5 text-title font-semibold text-[var(--text-primary)] md:col-span-1 md:col-start-3 md:row-start-2 md:pt-0">
          {row.name}
        </span>
        <span className="col-span-3 row-start-2 text-note text-[var(--text-muted)] md:col-span-1 md:col-start-3 md:row-start-4">
          {row.notInView && (
            <span data-not-in-view className="block">
              {notInViewText(row.notInView, now)}
            </span>
          )}
          {countsTwoKinds(row.name) && <span className="block">{TWO_KINDS}</span>}
        </span>
        {badge && row.badge && (
          // beside the goods it stands right of the state, in a column of its own
          <span data-reliability={row.badge} className="col-span-3 row-start-3 text-note text-[var(--text-muted)] md:col-start-3 md:col-span-1 md:ml-[118px] md:self-baseline">
            {reliabilityLine(row.badge)}
          </span>
        )}
        <Stock row={row} old={old} />
      </Link>
    </li>
  );
}

const COLUMNS = "grid-cols-[minmax(0,1fr)_auto_116px] gap-x-2";

/** The goods, the number and the state of one product. */
function Stock({ row, old }: { row: ShelfNowRow; old: boolean }) {
  const away = row.status === "NOT_IN_VIEW";
  return (
    <>
      <span className={`row-start-4 flex min-w-0 items-end pt-2 md:col-start-1 md:row-span-5 md:row-start-1 ${old ? "" : "md:bg-[var(--surface-elevated)]"}`}>
        <Bay picture={unitPicture({ image_url: row.imageUrl, pack_type: row.packType })} units={row.units} status={row.status} old={old} />
      </span>
      <span className="row-start-4 self-end pb-1.5 md:col-start-2 md:row-span-3 md:row-start-2 md:self-start md:pb-0 md:pt-1">
        <Count units={away ? null : row.units} status={row.status} old={old} />
      </span>
      <StateWord status={row.status} old={old} className="row-start-4 mb-2.5 self-end md:col-start-3 md:row-start-3 md:mb-0 md:self-baseline" />
    </>
  );
}

/** A product's bay in the place of its change, for a phone, where the shelf itself is out of sight. */
export function ShelfPeek({ row, old }: { row: ShelfNowRow; old: boolean }) {
  return (
    <div data-shelf-peek className="border-2 border-[var(--mark)] px-2.5 pt-2 xl:hidden">
      <p className="text-note text-[var(--text-secondary)]">{shelfHeading(old)}</p>
      <div className={`grid ${COLUMNS} border-b-[1.5px] border-[var(--steel)] mb-2.5`}>
        <Stock row={row} old={old} />
      </div>
    </div>
  );
}

function ShelfLoading() {
  return (
    <ul aria-label="Loading products">
      {Array.from({ length: 5 }, (_, i) => (
        <li key={i} className="flex items-end gap-3 border-b-[1.5px] border-[var(--steel)] pt-2">
          <Skeleton className="h-[calc(230*var(--mm))] w-[calc(var(--bay)/2)] rounded-none!" />
          <span className="flex flex-col gap-2 self-center md:ml-[calc(var(--bay)/2)]">
            <Skeleton className="h-4 w-[180px]" />
            <Skeleton className="h-3 w-[80px]" />
          </span>
        </li>
      ))}
    </ul>
  );
}
