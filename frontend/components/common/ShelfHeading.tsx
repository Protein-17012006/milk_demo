"use client";

// What stands over the drawn shelf on Home and the Dashboard: whether its numbers are of now, what they add up to, and,
// once they are old, one sentence that says so.

import React from "react";
import { shelfHeading } from "@/lib/reading-line";
import { oldNumbersText } from "@/lib/shelf-notes";
import { shelfNowSummary, summaryParts, type ShelfNowRow } from "@/lib/shelf-now";
import { Skeleton } from "@/components/ui/Skeleton";
import { useFadeOnChange } from "./news";

interface ShelfHeadingProps {
  /** The plan's products; null until the first answer. */
  plan: ShelfNowRow[] | null;
  readAt: string | null;
  old: boolean;
  now: Date;
  failed: boolean;
  /** Home leaves the sums out: it names every product that is short. */
  sums?: boolean;
}

/** Said first: a product that is short. */
const LOUD = new Set(["out", "check", "low"]);

export function ShelfHeading({ plan, readAt, old, now, failed, sums = false }: ShelfHeadingProps) {
  const summary = useFadeOnChange<HTMLParagraphElement>(readAt);
  const oldText = plan !== null && plan.length > 0 && old ? oldNumbersText(readAt, now) : null;
  return (
    <div className="min-w-0">
      <h2 className="text-number font-semibold tracking-[-0.01em] text-[var(--text-primary)]">{plan === null ? "The shelf" : shelfHeading(old)}</h2>
      {sums && plan === null && !failed && <Skeleton className="mt-1.5 h-[13px] w-[240px]" />}
      {sums && plan !== null && plan.length > 0 && (
        <p ref={summary} data-shelf-summary className="mt-0.5 text-body text-[var(--text-secondary)]">
          {summaryParts(shelfNowSummary(plan)).map((part, i) => (
            <React.Fragment key={part.key}>
              {i > 0 && " · "}
              <span data-kpi={part.key} data-kpi-value={part.n} className={LOUD.has(part.key) ? "font-semibold text-[var(--text-primary)]" : ""}>
                {part.text}
              </span>
            </React.Fragment>
          ))}
        </p>
      )}
      {oldText && (
        <p data-old-numbers className="mt-1 text-body font-medium text-[var(--text-primary)]">
          {oldText}
        </p>
      )}
    </div>
  );
}
