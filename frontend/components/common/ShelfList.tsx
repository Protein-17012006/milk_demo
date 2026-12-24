"use client";

// The shelf as a list, the same on Home and the Dashboard: one row for every product, what is short first, with its
// picture, its number and its state. A row opens the product's card over the page, Up and Down go from row to row. The
// Dashboard adds two cells to each row, what the last two days brought.

import React, { useRef } from "react";
import Link from "next/link";
import { productHref } from "@/lib/links";
import { reliabilityLine } from "@/lib/reliability-ui";
import { stockStatusLabel, type ShelfNowRow } from "@/lib/shelf-now";
import { openProduct } from "@/components/category/ProductWindow";
import { StockState } from "@/components/ui/StockState";
import { useFadeOnChange, useReadingNews } from "./news";
import { ProductPicture } from "./ProductRow";

/** The columns of a row, and of the headings above it, where the two days have room. */
export const DAY_COLUMNS = "@[860px]:grid-cols-[36px_minmax(0,1fr)_190px_150px_196px]";

interface ShelfListProps {
  /** Every product of the plan: what a new reading is compared with, whether its row is on show or not. */
  plan: ShelfNowRow[];
  /** The rows on show. */
  rows: ShelfNowRow[];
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

export function ShelfList({ plan, rows, readAt, old, note, rated = false, days }: ShelfListProps) {
  const list = useRef<HTMLUListElement>(null);
  const before = useReadingNews(plan, readAt, list);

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
    <ul ref={list} onKeyDown={step} className="divide-y divide-[var(--border-subtle)]">
      {rows.map((r) => (
        <ShelfRow key={r.skuId} row={r} before={before?.get(r.skuId) ?? null} old={old} note={note(r)} rated={rated} days={days?.(r)} />
      ))}
    </ul>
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
}

function ShelfRow({ row, before, old, note, rated, days }: ShelfRowProps) {
  const units = unitsOf(row);
  const badge = rated && row.status !== "IN_STOCK" ? row.badge : null;
  return (
    <li
      data-sku-row={row.name}
      data-sku={row.skuId}
      data-status={row.status}
      data-check={row.check ? "" : undefined}
      data-news={before ? "" : undefined}
      className="relative transition-colors hover:bg-[var(--surface-subtle)] has-[a:focus-visible]:outline-2 has-[a:focus-visible]:-outline-offset-2 has-[a:focus-visible]:outline-[var(--focus)]"
    >
      {/* a phone: the name has the whole first line, the number and the state stand under it */}
      <div className={`grid min-h-[57px] grid-cols-[36px_minmax(0,1fr)] items-center gap-x-3 gap-y-1.5 px-5 py-2.5 md:grid-cols-[36px_minmax(0,1fr)_auto] ${days ? DAY_COLUMNS : ""}`}>
        <ProductPicture imageUrl={row.imageUrl} />
        <div className="min-w-0">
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
            className="block text-body font-medium text-[var(--text-primary)] outline-none before:absolute before:inset-0 before:z-[1]"
          >
            {row.name}
          </Link>
          {(note || badge) && (
            <p className="text-note text-[var(--text-muted)]">
              {note && <span data-note>{note}</span>}
              {note && badge && " · "}
              {badge && <span data-reliability={badge}>{reliabilityLine(badge)}</span>}
            </p>
          )}
        </div>
        <Stock row={row} before={before} old={old} />
        {days}
      </div>
      {before && (
        <span aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
          <span data-light className="absolute inset-y-0 left-0 w-0 opacity-0">
            <span className="absolute inset-y-0 right-0 w-[130px] bg-gradient-to-l from-[var(--mark)] to-transparent opacity-20" />
          </span>
        </span>
      )}
      {before && <span data-stay aria-hidden="true" className="pointer-events-none absolute bottom-0 left-0 top-0 w-[2px] bg-[var(--mark)] opacity-0" />}
    </li>
  );
}

const unitsOf = (row: ShelfNowRow) => (row.status === "NOT_IN_VIEW" ? null : row.units);

/** What is new and, while the light passes, what was there before it. */
function Turn({ is, was, className = "" }: { is: React.ReactNode; was: React.ReactNode; className?: string }) {
  return (
    <>
      <span data-is className={className}>{is}</span>
      {was && <span data-was aria-hidden="true" className={`absolute inset-0 ${className}`}>{was}</span>}
    </>
  );
}

/** The number of one product and its state, each in its own column. */
function Stock({ row, before, old }: { row: ShelfNowRow; before: ShelfNowRow | null; old: boolean }) {
  const all = useFadeOnChange<HTMLDivElement>(`${row.units}|${row.status}|${Boolean(row.check)}`, Boolean(before));
  const state = (r: ShelfNowRow) => <StockState status={r.status} check={Boolean(r.check)} old={old} />;
  const number = (r: ShelfNowRow) => {
    const units = unitsOf(r);
    return (
      <>
        <span data-units={units ?? ""} className="text-title font-semibold tabular-nums text-[var(--text-primary)]">
          {units ?? "–"}
        </span>
        {units !== null && ` ${units === 1 ? "unit" : "units"}`}
      </>
    );
  };
  return (
    <div ref={all} className="col-start-2 flex items-center gap-3 md:col-start-3 md:justify-end">
      <span className="relative whitespace-nowrap text-right text-note text-[var(--text-muted)]">
        <Turn is={number(row)} was={before && number(before)} />
      </span>
      <span data-words className="relative flex">
        <Turn className="flex" is={state(row)} was={before && state(before)} />
      </span>
    </div>
  );
}
