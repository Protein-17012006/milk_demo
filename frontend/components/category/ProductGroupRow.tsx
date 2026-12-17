"use client";

import React from "react";
import Image from "next/image";
import { ChevronRight } from "lucide-react";
import type { ProductGroup } from "@/lib/product-groups";
import type { CategoryColumns } from "@/lib/products-ui";
import { getConfidenceColor } from "./ProductRow";

interface ProductGroupRowProps {
  group: ProductGroup;
  expanded: boolean;
  /** Which of the optional columns this account sees (lib/products-ui categoryColumns). */
  columns: CategoryColumns;
  onToggleExpand(): void;
}

/** Summary row of one product line (brand · subcategory); its SKUs render under it when expanded. */
export function ProductGroupRow({ group, expanded, columns, onToggleExpand }: ProductGroupRowProps) {
  const n = group.variants.length;
  const conf = group.confidence;
  const barWidthPct = conf === null ? 0 : Math.min(100, Math.max(12, Math.round(conf * 100)));

  return (
    <div
      data-group-row
      data-group-key={group.key}
      role="button"
      tabIndex={0}
      aria-expanded={expanded}
      aria-label={`${group.label}: ${expanded ? "hide" : "show"} ${n} variants`}
      onClick={onToggleExpand}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onToggleExpand();
        }
      }}
      className="flex min-h-[64px] items-center bg-[var(--canvas-bg)] px-4 py-3.5 transition-colors hover:bg-[var(--surface-subtle)] cursor-pointer"
    >
      {/* Product line */}
      <div className="flex flex-[2.4] min-w-[240px] items-center gap-[10px] pr-[12px]">
        <ChevronRight
          className={`h-[16px] w-[16px] shrink-0 text-[var(--text-muted)] transition-transform ${
            expanded ? "rotate-90" : ""
          }`}
          strokeWidth={2}
        />
        <div className="relative h-[40px] w-[40px] shrink-0 overflow-hidden rounded-[10px] border border-[var(--border-subtle)] bg-[var(--surface-subtle)]">
          <Image
            src={group.thumbnail}
            alt=""
            width={40}
            height={40}
            className="h-full w-full object-cover"
          />
        </div>
        <div className="min-w-0">
          <p className="line-clamp-2 text-[13.5px] font-medium leading-[18px] text-[var(--text-primary)]">
            {group.label}
          </p>
          <p className="text-[12px] leading-[16px] text-[var(--text-muted)]">
            {n} {n === 1 ? "variant" : "variants"} · {group.variantsOnShelf} on shelf
          </p>
        </div>
      </div>

      {/* Category */}
      <div className="flex w-[126px] shrink-0 items-center pr-[12px]">
        <span className="rounded-full bg-[var(--surface-pill)] px-2.5 py-[3px] text-[11px] font-medium leading-tight text-[var(--text-secondary)]">
          {group.primaryCategory}
        </span>
      </div>

      {/* Pack */}
      <div className="w-[82px] shrink-0 pr-[12px] text-[12.5px] font-medium leading-tight text-[var(--text-primary)]">
        {group.packLabel}
      </div>

      {/* SKU count (the team) */}
      {columns.skuCode && (
        <div className="w-[152px] shrink-0 pr-[12px] text-[12px] font-medium text-[var(--text-muted)]">
          {n} {n === 1 ? "SKU" : "SKUs"}
        </div>
      )}

      {/* Total on-shelf stock */}
      <div className="flex w-[140px] shrink-0 items-baseline gap-[4px] pr-[12px]">
        <span className="text-[15px] font-semibold tabular-nums text-[var(--text-primary)]">{group.totalUnits}</span>
        <span className="text-[12px] font-normal text-[var(--text-muted)]">units</span>
      </div>

      {/* Unit-weighted confidence (the team) */}
      {columns.confidence && (
        <div
          className="flex w-[140px] shrink-0 flex-col gap-[6px] pr-[12px]"
          title="Average confidence weighted by units, over the variants on the shelf"
        >
          <div className="flex items-center gap-[6px]">
            <span className="text-[13px] font-semibold leading-none tabular-nums text-[var(--text-primary)]">
              {conf === null ? "—" : `${Math.round(conf * 100)}%`}
            </span>
            {group.flaggedCount > 0 && (
              <span className="rounded-full bg-[var(--cta-soft-bg)] px-2 py-[1px] text-[10.5px] font-medium text-[var(--cta-soft-text)]">
                {group.flaggedCount} flagged
              </span>
            )}
          </div>
          {conf !== null && (
            <div className="h-[4px] w-[72px] overflow-hidden rounded-full bg-[var(--surface-pill)]">
              <div
                className="h-full rounded-full"
                style={{ width: `${barWidthPct}%`, backgroundColor: getConfidenceColor(conf) }}
              />
            </div>
          )}
        </div>
      )}

      {/* Stores (more than one store) */}
      {columns.stores && (
        <div className="flex w-[128px] shrink-0 items-baseline gap-[1px] pr-[12px]">
          <span className="text-[16px] font-semibold leading-none tabular-nums text-[var(--text-primary)]">
            {group.storesAvailable}
          </span>
          <span className="text-[12px] font-normal leading-none text-[var(--text-muted)]">
            /{group.storesTotal} stores
          </span>
        </div>
      )}

      {/* No actions: View belongs to each SKU */}
      <div className="w-[64px] shrink-0" />
    </div>
  );
}
