// The line under the title of Home, Dashboard and Category: when the shelf was last read. Orange once that is old.

import React from "react";
import type { Reading } from "@/lib/reading-line";
import { Skeleton } from "@/components/ui/Skeleton";

/** reading: null while the product list is on its way. */
export function ReadingLine({ reading }: { reading: Reading | null }) {
  if (!reading) return <Skeleton className="mt-1.5 h-[14px] w-[210px]" />;
  return (
    <p data-reading-line={reading.old ? "old" : "fresh"} className="mt-1 text-body text-[var(--text-muted)]">
      <span className={reading.old ? "font-medium text-[var(--cta-soft-text)]" : ""}>{reading.text}</span>
      {reading.note && ` · ${reading.note}`}
    </p>
  );
}
