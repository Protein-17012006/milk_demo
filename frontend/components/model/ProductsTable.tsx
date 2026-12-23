"use client";

// Each product both ways and what went wrong with it, the ones with most mistakes first.

import React, { useState } from "react";
import type { ApiModelSummary } from "@/lib/api-types";
import { noneRated, productRows, type ProductRow } from "@/lib/accuracy";
import { PRODUCT_NOTE, missedNoFlavourText } from "@/lib/model-ui";
import { NONE_RATED, reliabilityLine } from "@/lib/reliability-ui";
import { count } from "@/lib/format";
import { Button } from "@/components/ui/Button";

/** Above this many products, the ones without a mistake are folded away. */
const SHOWN = 12;

// a phone: the counts and the mistakes stand under the name
const GRID = "grid gap-x-3 sm:grid-cols-[minmax(0,2fr)_90px_90px_minmax(0,2fr)]";

function Row({ row, reliability }: { row: ProductRow; reliability: boolean }) {
  return (
    <li className={`${GRID} py-2 text-body text-[var(--text-primary)]`}>
      <div className="min-w-0">
        <p className="font-medium">{row.name}</p>
        {reliability && row.badge && <p className="text-note text-[var(--text-muted)]">{reliabilityLine(row.badge)}</p>}
      </div>
      <p className="tabular-nums">
        <span className="text-[var(--text-muted)] sm:hidden">Named right </span>
        {row.named}
      </p>
      <p className="tabular-nums">
        <span className="text-[var(--text-muted)] sm:hidden">Found right </span>
        {row.found}
      </p>
      <p className="min-w-0 text-[var(--text-secondary)]">{row.wrong.join(", ")}</p>
    </li>
  );
}

export function ProductsTable({ summary, reliability }: { summary: ApiModelSummary; reliability: boolean }) {
  const [all, setAll] = useState(false);
  const rows = productRows(summary);
  const clean = rows.length > SHOWN ? rows.filter((r) => r.wrong.length === 0) : [];
  const shown = all || clean.length === 0 ? rows : rows.filter((r) => r.wrong.length > 0);
  if (rows.length === 0) return null;
  const unrated = reliability && noneRated(rows);
  const noFlavour = missedNoFlavourText(summary.missed_flavour_not_visible);
  return (
    <div data-per-sku>
      <div className={`${GRID} border-b border-[var(--border-subtle)] pb-1.5 text-note font-medium text-[var(--text-muted)]`}>
        <h3 className="text-body text-[var(--text-primary)]">Products</h3>
        <span className="max-sm:hidden">Named right</span>
        <span className="max-sm:hidden">Found right</span>
        <span className="max-sm:hidden">What went wrong</span>
      </div>
      {unrated && <p className="pt-2 text-note text-[var(--text-muted)]">{NONE_RATED}</p>}
      <ul className="divide-y divide-[var(--border-subtle)]">
        {shown.map((row) => (
          <Row key={row.sku} row={row} reliability={reliability && !unrated} />
        ))}
      </ul>
      {clean.length > 0 && (
        <Button kind="quiet" size={32} aria-expanded={all} onClick={() => setAll((a) => !a)} className="-ml-3">
          {count(clean.length, "product")} without a mistake
        </Button>
      )}
      <p className="mt-1 text-note text-[var(--text-muted)]">{PRODUCT_NOTE}</p>
      {noFlavour && <p className="text-note text-[var(--text-muted)]">{noFlavour}</p>}
    </div>
  );
}
