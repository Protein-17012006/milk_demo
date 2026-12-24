// One product as Home and Category list it: one unit standing on the line of its row, name, units and stock state, and for
// what needs a look how far its count can be trusted. A click anywhere opens the product's card.

import React from "react";
import Link from "next/link";
import type { ReliabilityBadge } from "@/lib/api-types";
import { checkText, type SeenAgain } from "@/lib/check-shelf";
import { productHref } from "@/lib/links";
import { reliabilityLine } from "@/lib/reliability-ui";
import { notInViewText, type NotInView, type StockStatus } from "@/lib/shelf-now";
import { unitPicture } from "@/lib/unit-picture";
import { FOCUS_INSIDE } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { StockState } from "@/components/ui/StockState";
import { Unit } from "./ShelfParts";

export interface ProductRowProps {
  name: string;
  imageUrl: string | null | undefined;
  /** "Can" or "Box": the shape of the plain pack of a product without a picture. */
  packType: string | null | undefined;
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

export function ProductRow({ name, imageUrl, packType, units, status, seen, badge, notInView, old, now, onOpen }: ProductRowProps) {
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
        className={`relative flex min-h-[58px] flex-wrap items-center gap-x-3 gap-y-1.5 px-5 py-2.5 transition-colors hover:bg-[var(--surface-subtle)] ${FOCUS_INSIDE}`}
      >
        <span className="w-9 shrink-0" />
        {/* its feet on the line under the row, however high the words make it */}
        <span className="absolute bottom-0 left-5 flex w-9 justify-center [--mm:0.2px]">
          <Unit picture={unitPicture({ image_url: imageUrl, pack_type: packType })} />
        </span>
        <span className="min-w-0 flex-1 basis-[calc(100%-48px)] sm:basis-0">
          <span className="line-clamp-3 text-body font-medium text-[var(--text-primary)]">{name}</span>
          {notInView && (
            <span data-not-in-view className="block text-note text-[var(--text-muted)]">
              {notInViewText(notInView, now)}
            </span>
          )}
          {seen && (
            <span data-check-text className="block text-note text-[var(--text-secondary)]">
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
            <StockState status={status} check={seen?.lately ?? false} old={old} className="w-[132px]" />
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
        <li key={i} className="flex h-[58px] items-center gap-3 px-5">
          <span className="flex w-9 shrink-0 justify-center self-end">
            <Skeleton className="h-[46px] w-[15px]" />
          </span>
          <div className="flex min-w-0 flex-1 flex-col gap-1.5">
            <Skeleton className="h-[13px] w-[45%]" />
            <Skeleton className="h-[11px] w-[90px]" />
          </div>
          <Skeleton className="h-[18px] w-[104px]" />
        </li>
      ))}
    </ul>
  );
}
