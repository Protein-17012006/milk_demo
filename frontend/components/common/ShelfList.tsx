"use client";

// The drawn shelf, the same on Home and the Dashboard: one row for every product, its goods on the steel line, then the
// number, then the name, so the three are read in one look. The products that need a look stand first and say what is
// known; the others stand under one "In stock". A row opens the product's card over the page, Up and Down go from row to
// row. The Dashboard adds two cells to each row, what the last two days brought.

import React, { useRef } from "react";
import Link from "next/link";
import { productHref } from "@/lib/links";
import { reliabilityLine } from "@/lib/reliability-ui";
import { bayWidth, shelfSize } from "@/lib/shelf-bay";
import { stockStatusLabel, type ShelfNowRow } from "@/lib/shelf-now";
import { unitPicture } from "@/lib/unit-picture";
import { openProduct } from "@/components/category/ProductWindow";
import { Skeleton } from "@/components/ui/Skeleton";
import { StockState } from "@/components/ui/StockState";
import { useFadeOnChange, useReadingNews } from "./news";
import { Bay, Count, Lamp } from "./ShelfParts";

// One scale for every unit on the shelf, in pixels for a millimetre: a can is 80 px tall, 48 where the plan is long and 56
// on a phone (36 there for a long plan). A row is as high as a can, whatever stands in it, so nothing moves when a product
// runs out; on a phone that is the part under the name.
const SCALE = {
  roomy: "[--mm:0.244px] md:[--mm:0.348px] [--row:calc(230*var(--mm)+5px)]",
  close: "[--mm:0.157px] [--gap:20px] [--flat:32px] [--tag:28px] [--digits:18px] md:[--mm:0.209px] md:[--gap:999px] md:[--flat:auto] [--row:calc(230*var(--mm)+4px)]",
};
// 5 cans side by side, or 8 where a product has more than 5
const WIDTH = { narrow: "md:[--bay:calc(5*76*var(--mm)+28px)]", wide: "md:[--bay:calc(8*76*var(--mm)+23px)]" };

/** For what holds the shelf and its headings: the sizes they share, and @container, which the day columns ask for room.
 * shown: the rows that are on show, where that is not the whole plan: the bays are as wide as their goods need. */
export const shelfScale = (plan: ShelfNowRow[] | null, shown = plan): string =>
  `@container [--bay:calc(8*76*var(--mm)+21px)] ${WIDTH[bayWidth((shown ?? []).map((r) => r.units))]} ${SCALE[shelfSize(plan?.length ?? 0)]}`;

/** The columns of a row, and of the headings above it. */
export const DAY_COLUMNS = "@[860px]:grid-cols-[var(--bay)_44px_minmax(0,1fr)_168px_192px]";

export interface ShelfGroup {
  /** Over its rows, in place of the same word in each of them. */
  heading?: string;
  rows: ShelfNowRow[];
}

interface ShelfListProps {
  /** Every product of the plan: what a new reading is compared with, whether its row is on show or not. */
  plan: ShelfNowRow[];
  groups: ShelfGroup[];
  /** The time of the reading they are of, ISO in UTC+7. */
  readAt: string | null;
  old: boolean;
  /** The small line under a name: one sentence, or null. */
  note: (row: ShelfNowRow) => string | null;
  /** Says how far the count of a product that is short can be trusted. */
  rated?: boolean;
  /** The two cells at the right end, where there is room for them. */
  days?: (row: ShelfNowRow) => React.ReactNode;
}

export function ShelfList({ plan, groups, readAt, old, note, rated = false, days }: ShelfListProps) {
  const list = useRef<HTMLDivElement>(null);
  const before = useReadingNews(plan, readAt, list);
  const long = shelfSize(plan.length) === "close";

  const step = (e: React.KeyboardEvent) => {
    const by = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (!by || e.altKey || e.ctrlKey || e.metaKey) return;
    const links = [...(list.current?.querySelectorAll<HTMLElement>("[data-sku-row] a") ?? [])];
    const at = links.indexOf(e.target as HTMLElement);
    if (at < 0) return;
    e.preventDefault();
    links[at + by]?.focus();
  };

  return (
    <div ref={list} onKeyDown={step}>
      {groups.map(
        ({ heading, rows }) =>
          rows.length > 0 && (
            <React.Fragment key={heading ?? ""}>
              {heading && <h3 className="pb-0.5 pt-3.5 text-body font-medium text-[var(--text-secondary)] max-md:pt-3">{heading}</h3>}
              <ul>
                {rows.map((r) => (
                  <ShelfRow key={r.skuId} row={r} before={before?.get(r.skuId) ?? null} old={old} note={note(r)} rated={rated} days={days?.(r)} long={long} />
                ))}
              </ul>
            </React.Fragment>
          )
      )}
    </div>
  );
}

interface ShelfRowProps {
  row: ShelfNowRow;
  /** How it stood before the reading that has just come, while the light passes over it. */
  before: ShelfNowRow | null;
  old: boolean;
  note: string | null;
  rated: boolean;
  days?: React.ReactNode;
  /** One of a long list: on a phone it leaves the reliability of its count to the product's card, so more is in sight. */
  long: boolean;
}

function ShelfRow({ row, before, old, note, rated, days, long }: ShelfRowProps) {
  const short = row.status !== "IN_STOCK";
  const units = unitsOf(row);
  return (
    <li
      data-sku-row={row.name}
      data-sku={row.skuId}
      data-status={row.status}
      data-check={row.check ? "" : undefined}
      data-news={before ? "" : undefined}
      // orange has one meaning here: where the mouse is, or the keyboard
      className="relative isolate border-b-[1.5px] border-[var(--steel)] after:pointer-events-none after:absolute after:-inset-x-2.5 after:-bottom-[1.5px] after:-top-[1.5px] after:border-2 after:border-transparent hover:after:border-[var(--mark)] has-[a:focus-visible]:after:border-[var(--focus)]"
    >
      {/* a phone: the name has the whole first line, under it what is known of it, then the goods, the number and the state */}
      <div className={`relative grid grid-cols-[minmax(0,1fr)_44px_124px] gap-x-2 md:min-h-[var(--row)] md:grid-cols-[var(--bay)_44px_minmax(0,1fr)] md:gap-x-3 ${days ? DAY_COLUMNS : ""}`}>
        {!old && <Lamp />}
        <Stock row={row} before={before} old={old} />
        <div className="col-span-3 row-start-1 flex min-w-0 flex-col pt-[7px] md:col-span-1 md:col-start-3 md:justify-center md:py-1">
          <Link
            href={productHref(row.name)}
            prefetch={false}
            scroll={false}
            aria-label={`${row.name}: ${units === null ? "" : `${units} ${units === 1 ? "unit" : "units"}, `}${stockStatusLabel(row.status, Boolean(row.check))}`}
            onClick={(e) => {
              if (e.ctrlKey || e.metaKey || e.shiftKey) return; // another tab: the card on Category
              e.preventDefault();
              openProduct(row.name);
            }}
            // the whole row can be pressed; its outline is that of the row
            className="text-title font-semibold leading-[1.3] text-[var(--text-primary)] outline-none before:absolute before:inset-0 before:z-[1]"
          >
            {row.name}
          </Link>
          {/* beside the state how far the count can be trusted, under them the sentence; a phone has the sentence first */}
          {(short || note) && (
            <p className="flex flex-wrap items-center gap-x-3 text-note text-[var(--text-muted)]">
              {short && <State row={row} before={before} old={old} className="max-md:hidden" />}
              {short && rated && row.badge && <span data-reliability={row.badge} className={long ? "max-md:hidden" : ""}>{reliabilityLine(row.badge)}</span>}
              {note && (
                <span data-note className="text-[var(--text-secondary)] max-md:order-first md:basis-full">
                  {note}
                </span>
              )}
            </p>
          )}
        </div>
        {days}
      </div>
      {before && (
        <span aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
          <span data-light className="absolute inset-y-0 left-0 w-0 opacity-0">
            <span className="absolute inset-y-0 right-0 w-[130px] bg-gradient-to-l from-[var(--mark)] to-transparent opacity-30" />
            <span className="absolute inset-y-0 right-0 w-[3px] bg-[var(--mark)]" />
          </span>
        </span>
      )}
      {before && <span data-stay aria-hidden="true" className="pointer-events-none absolute -left-2.5 bottom-0 top-0 w-[3px] bg-[var(--mark)] opacity-0" />}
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
  const state = (r: ShelfNowRow) => <StockState status={r.status} check={Boolean(r.check)} old={old} />;
  return (
    <span data-words className={`relative ${className}`}>
      <Turn className="flex" is={state(row)} was={before && state(before)} />
    </span>
  );
}

/** The goods and the number of one product, and on a phone its state. */
function Stock({ row, before, old }: StockProps) {
  const now = `${row.units}|${row.status}|${Boolean(row.check)}`;
  const goods = useFadeOnChange<HTMLSpanElement>(now, Boolean(before));
  const number = useFadeOnChange<HTMLSpanElement>(now, Boolean(before));
  const picture = unitPicture({ image_url: row.imageUrl, pack_type: row.packType });
  const bay = (r: ShelfNowRow) => <Bay picture={picture} units={r.units} status={r.status} old={old} />;
  const count = (r: ShelfNowRow) => <Count units={unitsOf(r)} status={r.status} check={Boolean(r.check)} old={old} />;
  return (
    <>
      {/* as high as the product stands, whether it is there or not; only a phone's long list draws the empty bays flat */}
      <span
        ref={goods}
        style={{ "--stand": `max(calc(var(--tag, 36px) + 4px), calc(${picture.tall} * var(--mm) + 5px))` } as React.CSSProperties}
        className={`relative row-start-2 flex min-w-0 items-end md:row-start-1 md:h-auto ${row.status === "OOS" ? "h-[var(--flat,var(--stand))]" : "h-[var(--stand)]"}`}
      >
        <Turn className="flex w-full items-end" is={bay(row)} was={before && bay(before)} />
      </span>
      <span ref={number} className="relative row-start-2 self-end pb-1.5 md:col-start-2 md:row-start-1 md:self-center md:pb-0">
        <Turn className="block w-full" is={count(row)} was={before && count(before)} />
      </span>
      {row.status !== "IN_STOCK" && <State row={row} before={before} old={old} className="row-start-2 self-end pb-[calc(var(--tag,36px)/2-4px)] md:hidden" />}
    </>
  );
}

export function ShelfLoading({ rows = 5 }: { rows?: number }) {
  return (
    <ul aria-label="Loading products">
      {Array.from({ length: rows }, (_, i) => (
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
