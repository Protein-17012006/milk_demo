"use client";

import React from "react";
import Image from "next/image";
import { Camera, Loader2 } from "lucide-react";
import { productThumbnail } from "@/lib/product-thumbnail";
import { BADGE_COLORS, badgePillText } from "@/lib/reliability-ui";
import { dataUnits, notInViewText, stockStatusLabel, type ShelfNowRow, type StockStatus } from "@/lib/shelf-now";
import { Skeleton } from "@/components/ui/Skeleton";

interface ShelfNowTableProps {
  /** The plan's products at the latest reading; null until the product list has come back. */
  rows: ShelfNowRow[] | null;
  /** The product list could not be read. */
  failed: boolean;
  /** Said in place of the rows when the account cannot read them yet (it waits for approval). */
  notice?: string | null;
  /** Opens the latest shelf photo; left out while there is no product list to take it from. */
  onOpenPhoto?: () => void;
  /** Why the photo cannot be opened (no frame was stored, or it did not load); null when it can. */
  photoReason?: string | null;
  /** The photo link is being renewed. */
  photoBusy?: boolean;
  /** The session, or the product list for the current Category, is still on its way (a Timeframe or Store change
   * keeps the rows: they do not depend on it). */
  loading?: boolean;
}

const STATUS_COLORS: Record<StockStatus, string> = {
  OOS: "bg-[var(--danger-bg)] text-[var(--danger-text)]",
  LOW: "bg-[var(--cta-soft-bg)] text-[var(--cta-soft-text)]",
  IN_STOCK: "bg-[var(--surface-pill)] text-[var(--text-secondary)]",
  NOT_IN_VIEW: "bg-[var(--surface-subtle)] text-[var(--text-muted)]",
};

/** What is on the shelf now, product by product: the first thing a viewer opens the Dashboard for. */
export function ShelfNowTable({ rows, failed, notice = null, onOpenPhoto, photoReason = null, photoBusy = false, loading = false }: ShelfNowTableProps) {
  const message =
    notice ??
    (failed
      ? "The product list could not be loaded."
      : rows !== null && rows.length === 0
        ? "No shelf plan yet. An administrator sets it in Settings."
        : null);
  // Rows still on their way show as a skeleton, like the Dashboard's other cards.
  const showSkeleton = loading || (message === null && rows === null);

  return (
    <div data-shelf-now className="flex h-full flex-col overflow-hidden rounded-2xl border border-[var(--border-subtle)] bg-[var(--canvas-bg)]">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 border-b border-[var(--border-subtle)] px-5 py-4">
        <div className="min-w-0">
          <h2 className="text-[15px] font-medium leading-[1.3] tracking-[-0.01em] text-[var(--text-primary)]">On the shelf now</h2>
          <p className="mt-0.5 text-[12px] leading-[1.4] text-[var(--text-muted)]">
            Each product on the shelf plan, at the latest reading.
          </p>
        </div>
        {onOpenPhoto && (
          <div className="flex flex-col items-end gap-1">
            <button
              type="button"
              data-shelf-photo
              disabled={Boolean(photoReason) || photoBusy}
              title={photoReason ?? "The frame these numbers were read from, with each product's boxes"}
              onClick={onOpenPhoto}
              className="inline-flex h-8 items-center justify-center gap-1.5 whitespace-nowrap rounded-full border border-[var(--border-subtle)] bg-[var(--surface-pill)] px-3 text-[12.5px] font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-pill-hover)] disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer"
            >
              {photoBusy ? <Loader2 className="h-[14px] w-[14px] animate-spin" /> : <Camera className="h-[14px] w-[14px]" strokeWidth={1.9} />}
              <span>Shelf photo</span>
            </button>
            {photoReason && (
              <span data-shelf-photo-reason className="max-w-[220px] text-right text-[11px] leading-[1.35] text-[var(--text-muted)]">
                {photoReason}
              </span>
            )}
          </div>
        )}
      </div>

      {showSkeleton ? (
        <div aria-label="Loading products on the shelf" className="divide-y divide-[var(--border-subtle)]">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="flex flex-wrap items-center gap-x-3 gap-y-1.5 px-5 py-3">
              <Skeleton className="h-9 w-9 shrink-0 rounded-lg" />
              <div className="flex min-w-0 flex-1 basis-[calc(100%-48px)] flex-col gap-1.5 sm:basis-0">
                <Skeleton className="h-[13px] w-[60%]" />
                <Skeleton className="h-[14px] w-[84px] rounded-full" />
              </div>
              <div className="ml-[48px] flex shrink-0 items-center gap-3 sm:ml-0">
                <Skeleton className="h-[17px] w-[56px]" />
                <Skeleton className="h-[20px] w-[92px] rounded-full" />
              </div>
            </div>
          ))}
        </div>
      ) : message ? (
        <p data-shelf-now-message className="px-5 py-8 text-center text-[13px] text-[var(--text-muted)]">
          {message}
        </p>
      ) : (
        <ul className="max-h-[430px] divide-y divide-[var(--border-subtle)] overflow-y-auto">
          {(rows ?? []).map((row) => (
            <li
              key={row.skuId}
              data-shelf-now-row
              data-status={row.status}
              // On a phone the name keeps the whole first line and the count sits under it: a name cut to
              // "Slide Chees…" could be any of four products.
              className="flex flex-wrap items-center gap-x-3 gap-y-1.5 px-5 py-3 transition-colors hover:bg-[var(--surface-subtle)]"
            >
              <div className="h-9 w-9 shrink-0 overflow-hidden rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-subtle)]">
                <Image
                  src={productThumbnail(row.imageUrl)}
                  alt=""
                  width={36}
                  height={36}
                  className="h-full w-full object-cover"
                />
              </div>
              <div className="min-w-0 flex-1 basis-[calc(100%-48px)] sm:basis-0">
                <p className="line-clamp-2 text-[13px] font-medium leading-[17px] text-[var(--text-primary)]">{row.name}</p>
                {row.notInView && (
                  <p data-not-in-view className="mt-0.5 text-[11.5px] leading-[1.35] text-[var(--text-muted)]">
                    {notInViewText(row.notInView, new Date())}
                  </p>
                )}
                {row.badge && (
                  <span
                    data-reliability={row.badge}
                    title="How far this product's count can be trusted, from the frames the team checked in the last 14 days"
                    className={`mt-1 inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-[10.5px] font-medium leading-tight ${BADGE_COLORS[row.badge]}`}
                  >
                    {badgePillText(row.badge)}
                  </span>
                )}
              </div>
              <div className="ml-[48px] flex shrink-0 items-center gap-3 sm:ml-0">
                <p className="whitespace-nowrap text-right">
                  <span data-units={dataUnits(row)} className="text-[16px] font-semibold leading-none tabular-nums text-[var(--text-primary)]">
                    {row.status === "NOT_IN_VIEW" ? "–" : row.units}
                  </span>
                  {row.status !== "NOT_IN_VIEW" && (
                    <>
                      {" "}
                      <span className="text-[12px] text-[var(--text-muted)]">{row.units === 1 ? "unit" : "units"}</span>
                    </>
                  )}
                </p>
                <span
                  className={`w-[94px] shrink-0 rounded-full px-2.5 py-0.5 text-center text-[11.5px] font-medium leading-tight ${STATUS_COLORS[row.status]}`}
                >
                  {stockStatusLabel(row.status)}
                </span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
