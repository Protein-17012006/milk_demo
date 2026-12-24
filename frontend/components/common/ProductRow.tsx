// One product as Category lists it: photo, name, units and stock state, and for what needs a look how far its count can be
// trusted. A click anywhere opens the product's card. The shelf of Home and the Dashboard uses the same picture and rows.

import React from "react";
import Image from "next/image";
import Link from "next/link";
import type { ReliabilityBadge } from "@/lib/api-types";
import { checkText, type SeenAgain } from "@/lib/check-shelf";
import { productHref } from "@/lib/links";
import { productThumbnail } from "@/lib/product-thumbnail";
import { reliabilityLine } from "@/lib/reliability-ui";
import { notInViewText, type NotInView, type StockStatus } from "@/lib/shelf-now";
import { FOCUS_INSIDE } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { StockState } from "@/components/ui/StockState";

export interface ProductRowProps {
  name: string;
  imageUrl: string | null | undefined;
  /** Units at the last reading; null where no number may be told. A product not in view shows a dash. */
  units: number | null;
  /** null: the product is not on the shelf plan, so it has no state. */
  status: StockStatus | null;
  /** The count is 0, but the camera saw the product again since: somebody has to look. */
  seen?: SeenAgain | null;
  /** How reliable the count is: for a product that needs a look, and not where the list says once that none is rated. */
  badge?: ReliabilityBadge | null;
  notInView?: NotInView | null;
  /** The reading is old: the state keeps its word and loses its colour. */
  old: boolean;
  now: Date;
  /** On Category itself: opens the card without leaving the page. */
  onOpen?: () => void;
}

/** A product's picture in its neutral box; the box keeps its place while there is no picture. */
export function ProductPicture({ imageUrl, size = 36 }: { imageUrl: string | null | undefined; size?: number }) {
  return (
    <span
      className="block shrink-0 overflow-hidden rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-subtle)]"
      style={{ width: size, height: size }}
    >
      <Image src={productThumbnail(imageUrl)} alt="" width={size} height={size} className="h-full w-full object-cover" />
    </span>
  );
}

export function ProductRow({ name, imageUrl, units, status, seen, badge, notInView, old, now, onOpen }: ProductRowProps) {
  const away = status === "NOT_IN_VIEW";
  return (
    <li data-sku-row={name} data-status={status ?? "OFF_PLAN"}>
      <Link
        href={productHref(name)}
        prefetch={false}
        scroll={false}
        onClick={(e) => {
          if (!onOpen || e.ctrlKey || e.metaKey || e.shiftKey) return;
          e.preventDefault();
          onOpen();
        }}
        // On a phone the name keeps the whole first line and the count sits under it: a name cut to "Slide Chees…"
        // could be any of four products.
        className={`flex flex-wrap items-center gap-x-3 gap-y-1.5 px-5 py-2.5 transition-colors hover:bg-[var(--surface-subtle)] ${FOCUS_INSIDE}`}
      >
        <ProductPicture imageUrl={imageUrl} />
        <span className="min-w-0 flex-1 basis-[calc(100%-48px)] sm:basis-0">
          <span className="line-clamp-3 text-body font-medium text-[var(--text-primary)]">{name}</span>
          {notInView && (
            <span data-not-in-view className="block text-note text-[var(--text-muted)]">
              {notInViewText(notInView, now)}
            </span>
          )}
          {seen && (
            <span data-check-text className="block text-note text-[var(--text-muted)]">
              {checkText(seen, now)}
            </span>
          )}
          {badge && (
            <span data-reliability={badge} className="block text-note text-[var(--text-muted)]">
              {reliabilityLine(badge)}
            </span>
          )}
        </span>
        <span className="ml-12 flex shrink-0 items-center gap-3 sm:ml-0">
          {(away || units !== null) && (
            <span className="whitespace-nowrap text-right text-note text-[var(--text-muted)]">
              <span data-units={away ? "" : (units ?? "")} className="text-title font-semibold tabular-nums text-[var(--text-primary)]">
                {away ? "–" : units}
              </span>
              {!away && ` ${units === 1 ? "unit" : "units"}`}
            </span>
          )}
          {status ? (
            <StockState status={status} check={seen?.lately ?? false} old={old} />
          ) : (
            <span className="text-note text-[var(--text-muted)]">Not on the shelf plan</span>
          )}
        </span>
      </Link>
    </li>
  );
}

/** Grey rows of the same height, while the list is on its way. */
export function ProductRowsLoading({ rows = 5 }: { rows?: number }) {
  return (
    <ul aria-label="Loading products" className="divide-y divide-[var(--border-subtle)]">
      {Array.from({ length: rows }, (_, i) => (
        <li key={i} className="flex h-[57px] items-center gap-3 px-5">
          <Skeleton className="h-9 w-9 shrink-0 rounded-lg" />
          <div className="flex min-w-0 flex-1 flex-col gap-1.5">
            <Skeleton className="h-[13px] w-[45%]" />
            <Skeleton className="h-[11px] w-[90px]" />
          </div>
          <Skeleton className="h-[20px] w-[106px] rounded-full" />
        </li>
      ))}
    </ul>
  );
}
