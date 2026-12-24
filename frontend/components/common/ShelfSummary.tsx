"use client";

// What the shelf adds up to, under its heading: "12 units · 1 to check · 1 low · 3 in stock".

import React from "react";
import { shelfNowSummary, summaryParts, type ShelfNowRow } from "@/lib/shelf-now";
import { Skeleton } from "@/components/ui/Skeleton";
import { useFadeOnChange } from "./news";

/** Said louder: a product that is short. */
const LOUD = new Set(["out", "check", "low"]);

/** plan: null until the first answer. */
export function ShelfSummary({ plan, readAt }: { plan: ShelfNowRow[] | null; readAt: string | null }) {
  const line = useFadeOnChange<HTMLSpanElement>(readAt);
  if (plan === null) return <Skeleton className="mt-1 h-[13px] w-[240px]" />;
  return (
    <span ref={line} data-shelf-summary>
      {summaryParts(shelfNowSummary(plan)).map((part, i) => (
        <React.Fragment key={part.key}>
          {i > 0 && " · "}
          <span data-kpi={part.key} data-kpi-value={part.n} className={LOUD.has(part.key) ? "font-medium text-[var(--text-primary)]" : ""}>
            {part.text}
          </span>
        </React.Fragment>
      ))}
    </span>
  );
}
