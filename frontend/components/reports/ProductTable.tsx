"use client";

// How often each product ran out and went low in the period, the worst first: counted in the changes themselves, so its
// sum is the figure "Times out of stock". It says so when it is not all of them.

import React, { useState } from "react";
import type { Read } from "@/lib/use-read";
import type { PeriodChanges } from "@/lib/use-changes";
import { DEFAULT_DAYS } from "@/lib/over-time";
import { productTally, tableNote } from "@/lib/period-line";
import { Button } from "@/components/ui/Button";
import { LoadFailed } from "@/components/ui/Notice";
import { Skeleton } from "@/components/ui/Skeleton";

const SHOWN = 10;

interface ProductTableProps {
  changes: Read<PeriodChanges>;
  days: number;
  /** "Times out of stock" of the same choice, as the backend counts it; null when it is not known. */
  figure: number | null;
}

export function ProductTable({ changes, days, figure }: ProductTableProps) {
  const [all, setAll] = useState(false);
  const { data } = changes;
  if (!data) return changes.failed ? <LoadFailed what="The changes" onRetry={changes.reload} busy={changes.busy} /> : <TableLoading />;
  if (data.tooMany && days > DEFAULT_DAYS) {
    return <p className="text-body text-[var(--text-secondary)]">{`This table goes up to ${DEFAULT_DAYS} days: ${days} days hold too many changes to count here.`}</p>;
  }
  const { rows, out, low } = productTally(data.items);
  if (rows.length === 0) return <p className="text-body text-[var(--text-secondary)]">No product ran out or went low.</p>;
  const note = tableNote({ complete: data.complete, out, oldest: data.items.at(-1)?.at ?? null }, figure);
  const most = Math.max(1, rows[0].out);
  const shown = all || rows.length <= SHOWN + 1 ? rows : rows.slice(0, SHOWN);
  const number = "w-[76px] py-2 text-right";
  return (
    <div>
      <table data-product-times className="w-full border-collapse text-body text-[var(--text-primary)]">
        <thead className="text-note text-[var(--text-muted)]">
          <tr className="border-b border-[var(--border-subtle)]">
            <th scope="col" className="py-1.5 text-left font-medium">
              Product
            </th>
            <th scope="col" className={`${number} font-medium`}>
              Ran out
            </th>
            <th scope="col" className={`${number} font-medium`}>
              Went low
            </th>
          </tr>
        </thead>
        <tbody>
          {shown.map((r) => (
            <tr key={r.skuId} className="border-b border-[var(--border-subtle)]">
              <th scope="row" className="py-2 pr-3 text-left font-medium leading-[1.3]">
                {r.name}
              </th>
              <td data-times-out={r.out} className={`${number} align-top text-title font-semibold`}>
                <span className="flex items-center justify-end gap-3">
                  {/* the same number as a length, so the worst is seen before it is read */}
                  <span aria-hidden="true" className="w-20 max-sm:hidden">
                    <span className="block h-1 rounded-full bg-[var(--chart)]" style={{ width: `${(r.out / most) * 100}%` }} />
                  </span>
                  <span className="min-w-[2ch]">{r.out}</span>
                </span>
              </td>
              <td className={`${number} align-top`}>{r.low}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="text-[var(--text-secondary)]">
            <th scope="row" className="py-2 text-left font-medium">
              Total
            </th>
            <td data-times-out-sum={out} className={number}>
              {out}
            </td>
            <td className={number}>{low}</td>
          </tr>
        </tfoot>
      </table>
      {shown.length < rows.length && (
        <Button kind="words" onClick={() => setAll(true)}>
          Show all {rows.length} products
        </Button>
      )}
      {note && (
        <p data-table-note className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-body text-[var(--text-secondary)]">
          {note}
          {!data.complete && (
            <Button size={32} busy={changes.busy} onClick={changes.reload}>
              Read the rest
            </Button>
          )}
        </p>
      )}
    </div>
  );
}

function TableLoading() {
  return (
    <div aria-label="Loading how often each product ran out" className="space-y-4 py-2">
      {Array.from({ length: 5 }, (_, i) => (
        <Skeleton key={i} className="h-[22px] w-full" />
      ))}
    </div>
  );
}
