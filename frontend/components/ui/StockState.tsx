// How a product's stock stands, in the site's words (four, and "Check the shelf" for a 0 the camera contradicts) and their
// colours. Red and orange mean now: on an old reading the word stays and the colour goes.

import React from "react";
import { stockStatusLabel, type StockStatus } from "@/lib/shelf-now";

const COLORS: Record<StockStatus, string> = {
  OOS: "bg-[var(--danger-bg)] text-[var(--danger-text)]",
  LOW: "bg-[var(--cta-soft-bg)] text-[var(--cta-soft-text)]",
  IN_STOCK: "bg-[var(--surface-pill)] text-[var(--text-secondary)]",
  NOT_IN_VIEW: "bg-[var(--surface-subtle)] text-[var(--text-muted)]",
};
const OLD = "bg-[var(--surface-pill)] text-[var(--text-secondary)]";

interface StockStateProps {
  status: StockStatus;
  /** The count is 0, but the camera saw the product again since. */
  check?: boolean;
  old?: boolean;
  /** It stands alone, not in a list: as wide as its word everywhere. */
  fit?: boolean;
}

export function StockState({ status, check = false, old = false, fit = false }: StockStateProps) {
  return (
    <span
      data-stock-state={status}
      data-check={check || undefined}
      // in a list as wide as the longest word, so the states stand in one column; under a name on a phone they do not
      className={`inline-block shrink-0 whitespace-nowrap rounded-full px-2.5 py-0.5 ${fit ? "" : "sm:w-[106px] sm:px-0"} text-center text-note font-medium ${old ? OLD : COLORS[status]}`}
    >
      {stockStatusLabel(status, check)}
    </span>
  );
}
