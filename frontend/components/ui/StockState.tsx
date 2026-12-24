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
}

export function StockState({ status, check = false, old = false }: StockStateProps) {
  return (
    <span
      data-stock-state={status}
      data-check={check || undefined}
      // as wide as its longest word, so the states of a list stand in one column
      className={`inline-block w-[106px] shrink-0 whitespace-nowrap rounded-full py-0.5 text-center text-note font-medium ${old ? OLD : COLORS[status]}`}
    >
      {stockStatusLabel(status, check)}
    </span>
  );
}
