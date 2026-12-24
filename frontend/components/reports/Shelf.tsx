"use client";

// The shelf at the last reading, drawn: one bay for every product of the plan, worst first. The number stands between
// the goods and the name, so the three are read in one look. A row leads to the product's card on Category.

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import type { ApiShelfEvent } from "@/lib/api";
import { momentText } from "@/lib/changes";
import { productHref } from "@/lib/links";
import { shelfHeading } from "@/lib/reading-line";
import { NONE_RATED, reliabilityLine } from "@/lib/reliability-ui";
import { countsTwoKinds, shelfSize, TWO_KINDS } from "@/lib/shelf-bay";
import { firstBays, noneRated, notInViewText, shelfNowSummary, summaryParts, type ShelfNowRow } from "@/lib/shelf-now";
import { unitPicture } from "@/lib/unit-picture";
import { useFadeOnChange, useReadingNews } from "@/components/common/news";
import { FRAME, type Pointed, pointing } from "@/components/common/pointing";
import { Bay, Count, Lamp } from "@/components/common/ShelfParts";
import { Button } from "@/components/ui/Button";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";
import { StockState } from "@/components/ui/StockState";
import { DaysButton, ProductDays } from "./ProductDays";

interface ShelfProps {
  /** The plan's products (shelfNowRows); null until the first answer. */
  rows: ShelfNowRow[] | null;
  /** The time of the reading they are of, ISO in UTC+7. */
  readAt: string | null;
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
  onAll: (all: boolean) => void;
  /** The product pointed at, here or in What changed. */
  pointed: Pointed | null;
  onPoint: (to: Pointed | null) => void;
  /** The product of the change that was pressed: its row comes into sight. */
  called: string | null;
  /** The newest changes of every product. */
  changes: ApiShelfEvent[];
  /** A day of a product's changes was pressed. */
  onDay: (day: string) => void;
}

export function Shelf({ rows, readAt, old, now, failed, busy, onRetry, action, all, onAll, pointed, onPoint, called, changes, onDay }: ShelfProps) {
  const planned = rows ?? [];
  const long = shelfSize(planned.length) === "close";
  const first = firstBays(planned, long);
  const shown = all ? planned : first;
  const unrated = noneRated(planned);

  const list = useRef<HTMLUListElement>(null);
  const before = useReadingNews(rows, readAt, list);
  const summary = useFadeOnChange<HTMLParagraphElement>(readAt);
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
                <p ref={summary} data-shelf-summary className="mt-0.5 text-body text-[var(--text-secondary)] max-md:col-span-2 max-md:row-start-2">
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
          <LoadFailed what="The shelf" onRetry={onRetry} busy={busy} className="mt-3" />
        ) : (
          <ShelfLoading />
        )
      ) : planned.length === 0 ? (
        <p data-shelf-message className="border-b-[1.5px] border-[var(--steel)] py-6 text-body text-[var(--text-muted)]">
          No shelf plan yet. An administrator sets it in Settings.
        </p>
      ) : (
        <>
          <ul ref={list} className="mt-2">
            {shown.map((r) => (
              <ShelfRow
                key={r.skuId}
                row={r}
                before={before?.get(r.skuId) ?? null}
                old={old}
                now={now}
                moment={momentText(r, changes, readAt, now)}
                badge={!unrated}
                long={long}
                on={pointed?.sku === r.skuId}
                onPoint={onPoint}
                changes={changes}
                onDay={onDay}
              />
            ))}
          </ul>
          <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 pt-2.5 empty:hidden">
            {first.length < planned.length && (
              <Button kind="words" onClick={() => onAll(!all)}>
                {all ? "Show fewer products" : `Show all ${planned.length} products`}
              </Button>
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

interface ShelfRowProps {
  row: ShelfNowRow;
  /** How it stood before the reading that has just come, while the light passes over it. */
  before: ShelfNowRow | null;
  old: boolean;
  now: Date;
  /** "ran out 06:35" */
  moment: string | null;
  badge: boolean;
  /** One of a long list: on a phone it leaves its Reliability to the product's card, so more of the shelf is in sight. */
  long: boolean;
  on: boolean;
  onPoint: (to: Pointed | null) => void;
  changes: ApiShelfEvent[];
  onDay: (day: string) => void;
}

function ShelfRow({ row, before, old, now, moment, badge, long, on, onPoint, changes, onDay }: ShelfRowProps) {
  const [open, setOpen] = useState(false);
  const own = changes.filter((c) => c.sku_id === row.skuId);
  const reliability = badge && row.badge && (
    <span data-reliability={row.badge} className="whitespace-nowrap">
      {reliabilityLine(row.badge)}
    </span>
  );
  const notes = [
    row.notInView && <span data-not-in-view>{notInViewText(row.notInView, now)}</span>,
    moment && (
      <span data-moment data-words data-is={before ? "" : undefined} className="inline-block whitespace-nowrap text-[var(--text-secondary)]">
        {moment}
      </span>
    ),
    reliability,
  ].filter(Boolean);
  return (
    <li
      data-sku-row={row.name}
      data-sku={row.skuId}
      data-status={row.status}
      data-on={on || undefined}
      data-news={before ? "" : undefined}
      className={`relative isolate border-b-[1.5px] border-[var(--steel)] ${FRAME}`}
      {...pointing({ sku: row.skuId }, onPoint)}
    >
      {/* a phone: the name has the whole first line, under it what is known of it, then the goods, the number and the state */}
      <div className="relative grid grid-cols-[minmax(0,1fr)_44px_112px] gap-x-2 md:min-h-[var(--row)] md:grid-cols-[var(--bay)_44px_minmax(0,1fr)] md:gap-x-3">
        {!old && <Lamp />}
        <Stock row={row} before={before} old={old} />
        <div className="col-span-3 row-start-1 flex min-w-0 flex-col pt-[var(--over)] md:col-span-1 md:col-start-3 md:justify-center md:py-1">
          <Link
            href={productHref(row.name)}
            prefetch={false}
            scroll={false}
            // the whole row can be pressed; its outline is that of the row
            className="text-title font-semibold leading-[1.3] text-[var(--text-primary)] outline-none before:absolute before:inset-0"
          >
            {row.name}
          </Link>
          {/* a tablet has no room for all three beside each other: what is known goes under the state */}
          <div className="flex items-center md:min-h-5 md:max-lg:flex-wrap">
            <State row={row} before={before} old={old} className="w-[112px] shrink-0 max-md:hidden" />
            <p className="min-w-0 text-note text-[var(--text-muted)] md:max-lg:order-last md:max-lg:basis-full">
              {notes.map((note, i) => (
                <span key={i} className={long && note === reliability ? "max-md:hidden" : ""}>
                  {i > 0 && " · "}
                  {note}
                </span>
              ))}
              {countsTwoKinds(row.name) && <span className="md:hidden">{notes.some((note) => !long || note !== reliability) && " · "}{TWO_KINDS}</span>}
            </p>
            {own.length > 0 && <DaysButton name={row.name} open={open} onOpen={setOpen} />}
          </div>
          {countsTwoKinds(row.name) && <p className="text-note text-[var(--text-muted)] max-md:hidden">{TWO_KINDS}</p>}
        </div>
      </div>
      {open && own.length > 0 && <ProductDays changes={own} now={now} onDay={onDay} />}
      {before && (
        <span aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
          <span data-light className="absolute inset-y-0 left-0 w-0 opacity-0">
            <span className="absolute inset-y-0 right-0 w-[130px] bg-gradient-to-l from-[var(--mark)] to-transparent opacity-30" />
            <span className="absolute inset-y-0 right-0 w-[3px] bg-[var(--mark)]" />
          </span>
        </span>
      )}
      {before && <span data-stay aria-hidden="true" className="pointer-events-none absolute -inset-x-2.5 -bottom-[1.5px] -top-[1.5px] border-2 border-[var(--mark)] opacity-0" />}
    </li>
  );
}

interface StockProps {
  row: ShelfNowRow;
  before?: ShelfNowRow | null;
  old: boolean;
}

/** What is new and, while the light passes, what was there before it. */
function Turn({ is, was, className = "" }: { is: React.ReactNode; was: React.ReactNode; className?: string }) {
  return (
    <>
      <span data-is className={className}>{is}</span>
      {was && <span data-was aria-hidden="true" className={`absolute inset-0 ${className}`}>{was}</span>}
    </>
  );
}

const unitsOf = (row: ShelfNowRow) => (row.status === "NOT_IN_VIEW" ? null : row.units);

function State({ row, before, old, className }: StockProps & { className: string }) {
  return (
    <span data-words className={`relative ${className}`}>
      <Turn className="flex" is={<StockState status={row.status} old={old} />} was={before && <StockState status={before.status} old={old} />} />
    </span>
  );
}

/** The goods and the number of one product, and on a phone its state. */
function Stock({ row, before, old }: StockProps) {
  const goods = useFadeOnChange<HTMLSpanElement>(`${row.units}|${row.status}`, Boolean(before));
  const count = useFadeOnChange<HTMLSpanElement>(`${row.units}|${row.status}`, Boolean(before));
  const picture = unitPicture({ image_url: row.imageUrl, pack_type: row.packType });
  const bay = (r: ShelfNowRow) => <Bay picture={picture} units={r.units} status={r.status} old={old} />;
  return (
    <>
      {/* as high as the product stands, whether it is there or not; only a phone's long list draws the empty bays flat */}
      <span ref={goods} style={{ "--stand": `max(calc(var(--tag, 36px) + 4px), calc(${picture.tall} * var(--mm) + 5px))` } as React.CSSProperties} className={`relative row-start-2 flex min-w-0 items-end md:row-start-1 md:h-auto ${row.status === "OOS" ? "h-[var(--flat,var(--stand))]" : "h-[var(--stand)]"}`}>
        <Turn className="flex w-full items-end" is={bay(row)} was={before && bay(before)} />
      </span>
      <span ref={count} className="relative row-start-2 self-end pb-1.5 md:col-start-2 md:row-start-1 md:self-center md:pb-0">
        <Turn className="block w-full" is={<Count units={unitsOf(row)} status={row.status} old={old} />} was={before && <Count units={unitsOf(before)} status={before.status} old={old} />} />
      </span>
      <State row={row} before={before} old={old} className="row-start-2 self-end pb-[calc(var(--tag,36px)/2-4px)] md:hidden" />
    </>
  );
}

/** A product's bay in the place of its change, for a phone, where the shelf itself is out of sight. */
export function ShelfPeek({ row, old }: { row: ShelfNowRow; old: boolean }) {
  return (
    <div data-shelf-peek className="pb-px pt-1 xl:hidden">
      <p className="text-note text-[var(--text-secondary)]">{shelfHeading(old)}</p>
      <div className="grid grid-cols-[minmax(0,1fr)_44px_112px] gap-x-2 md:grid-cols-[var(--bay)_44px_112px]">
        <span className="flex h-[calc(230*var(--mm)+4px)] items-end">
          <Bay picture={unitPicture({ image_url: row.imageUrl, pack_type: row.packType })} units={row.units} status={row.status} old={old} />
        </span>
        <span className="self-end pb-1.5">
          <Count units={unitsOf(row)} status={row.status} old={old} />
        </span>
        <StockState status={row.status} old={old} className="mb-3.5 self-end" />
      </div>
    </div>
  );
}

function ShelfLoading() {
  return (
    <ul aria-label="Loading products" className="mt-2">
      {Array.from({ length: 5 }, (_, i) => (
        <li key={i} className="flex h-[calc(var(--row)+1.5px)] items-end gap-3 border-b-[1.5px] border-[var(--steel)]">
          <Skeleton className="h-[calc(230*var(--mm))] w-[calc(var(--bay)/2)]" />
          <span className="flex flex-col gap-2 self-center md:ml-[calc(var(--bay)/2)]">
            <Skeleton className="h-4 w-[180px]" />
            <Skeleton className="h-3 w-[80px]" />
          </span>
        </li>
      ))}
    </ul>
  );
}
